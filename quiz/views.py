from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Count, Q
from .models import Question, Topic, UserAttempt
from .forms import QuestionForm
import random
import csv
import io

# --- Helpers ---
def get_random_message():
    return random.choice([
        "You've got this, Minha! ❤️", "Future Dr. Superstar!",
        "One question closer to perfection.", "Smart, capable, and unstoppable.",
        "Keep shining!", "Conquering the dental world, one tooth at a time.",
    ])

def get_or_create_topic_from_path(path_string):
    topic_names = [t.strip() for t in path_string.split('>')]
    parent_topic = None
    final_topic = None
    for name in topic_names:
        if not name: continue
        topic, created = Topic.objects.get_or_create(name=name, parent=parent_topic)
        parent_topic = topic
        final_topic = topic
    return final_topic

# ==========================================
# PUBLIC VIEWS
# ==========================================

def landing_page(request):
    return render(request, 'quiz/landing.html', {'daily_message': get_random_message()})

@login_required(login_url='/admin/login/')
def analytics_dashboard(request):
    user_attempts = UserAttempt.objects.filter(user=request.user)
    total_attempts = user_attempts.count()
    correct_attempts = user_attempts.filter(is_correct=True).count()
    
    percentage = 0
    if total_attempts > 0:
        percentage = round((correct_attempts / total_attempts) * 100, 1)

    weak_topics = Topic.objects.annotate(
        wrong_count=Count('questions__attempts', filter=Q(questions__attempts__is_correct=False, questions__attempts__user=request.user))
    ).filter(wrong_count__gt=0).order_by('-wrong_count')[:5]

    return render(request, 'quiz/analytics.html', {
        'total': total_attempts, 'correct': correct_attempts, 'percentage': percentage, 'weak_topics': weak_topics
    })

def dashboard(request):
    """
    Shows Topic Tree with Counts. Handles logic to ensure no empty/deleted questions are selected.
    """
    if request.method == 'POST':
        selected_topic_ids = request.POST.getlist('topics')
        mode = request.POST.get('mode', 'practice')
        filter_type = request.POST.getlist('filter_type')
        
        try: num_questions = int(request.POST.get('num_questions', 10))
        except: num_questions = 10
        try: time_limit = int(request.POST.get('time_limit', 0))
        except: time_limit = 0

        # Recursively find all topic IDs
        all_topic_ids = set(selected_topic_ids)
        topics_to_check = list(selected_topic_ids)
        while topics_to_check:
            parent_id = topics_to_check.pop(0)
            children = Topic.objects.filter(parent_id=parent_id).values_list('id', flat=True)
            for child_id in children:
                if str(child_id) not in all_topic_ids:
                    all_topic_ids.add(str(child_id))
                    topics_to_check.append(str(child_id))

        # Filter Questions
        questions = Question.objects.filter(topic__id__in=all_topic_ids)

        if filter_type and request.user.is_authenticated:
            user_attempts = UserAttempt.objects.filter(user=request.user)
            conditions = Q()
            if 'unseen' in filter_type:
                attempted_ids = user_attempts.values_list('question_id', flat=True)
                conditions |= ~Q(id__in=attempted_ids)
            if 'incorrect' in filter_type:
                wrong_ids = user_attempts.filter(is_correct=False).values_list('question_id', flat=True)
                conditions |= Q(id__in=wrong_ids)
            if 'correct' in filter_type:
                right_ids = user_attempts.filter(is_correct=True).values_list('question_id', flat=True)
                conditions |= Q(id__in=right_ids)
            questions = questions.filter(conditions)

        # Final List
        final_questions = list(questions.distinct())
        random.shuffle(final_questions)
        final_questions = final_questions[:num_questions]
        
        if not final_questions:
            return render(request, 'quiz/dashboard.html', {
                'topic_tree': get_topic_tree_with_counts(None),
                'error': "No questions found! (Check your filters or add questions to these topics)"
            })

        # Save to Session
        request.session['quiz_q_ids'] = [q.id for q in final_questions]
        request.session['user_answers'] = {} 
        request.session['flagged_ids'] = []  
        request.session['score'] = 0
        request.session['time_limit'] = time_limit * 60
        request.session['mode'] = mode
        
        return redirect('/quiz/take/?q=1') 

    # --- NEW HELPER: Get Tree with Question Counts ---
    def get_topic_tree_with_counts(parent=None):
        # We assume standard small database, simple recursion is fine
        topics = Topic.objects.filter(parent=parent).annotate(q_count=Count('questions'))
        tree = []
        for topic in topics:
            tree.append({
                'topic': topic,
                'count': topic.q_count, # Direct questions in this topic
                'children': get_topic_tree_with_counts(topic)
            })
        return tree

    return render(request, 'quiz/dashboard.html', {'topic_tree': get_topic_tree_with_counts(None)})

def take_quiz(request):
    q_ids = request.session.get('quiz_q_ids', [])
    
    # --- SYNC FIX: Filter out IDs that no longer exist in DB ---
    # This happens if a question was deleted while a session was active
    valid_q_ids = list(Question.objects.filter(id__in=q_ids).values_list('id', flat=True))
    
    # If the lists differ, update the session
    if len(valid_q_ids) != len(q_ids):
        # Re-order to match original shuffle, but remove missing
        valid_q_ids = [qid for qid in q_ids if qid in valid_q_ids]
        request.session['quiz_q_ids'] = valid_q_ids
        request.session.modified = True
        q_ids = valid_q_ids

    if not q_ids:
        return redirect('home')
    
    mode = request.session.get('mode', 'practice')
    total = len(q_ids)
    
    try: current_index = int(request.GET.get('q', 1)) - 1
    except: current_index = 0
    
    if current_index < 0: current_index = 0
    if current_index >= total: current_index = total - 1
    
    current_q_id = q_ids[current_index]
    
    # Use get_object_or_404 is safe now because we cleaned the list above
    question = get_object_or_404(Question, pk=current_q_id)
    
    user_answers = request.session.get('user_answers', {})
    flagged_ids = request.session.get('flagged_ids', [])
    selected_option = user_answers.get(str(current_q_id))
    is_flagged = current_q_id in flagged_ids
    feedback = None
    is_correct = None
    
    if request.method == 'POST':
        action = request.POST.get('action')
        
        if action == 'flag':
            if current_q_id in flagged_ids: flagged_ids.remove(current_q_id)
            else: flagged_ids.append(current_q_id)
            request.session['flagged_ids'] = flagged_ids
            return redirect(f'/quiz/take/?q={current_index + 1}')
            
        elif action == 'submit':
            choice = request.POST.get('option')
            if choice:
                user_answers[str(current_q_id)] = choice
                request.session['user_answers'] = user_answers
                
                if request.user.is_authenticated:
                    is_right = (choice == question.correct_answer)
                    UserAttempt.objects.create(
                        user=request.user, question=question, selected_option=choice, is_correct=is_right
                    )
                
                if mode == 'exam':
                    if current_index + 1 < total: return redirect(f'/quiz/take/?q={current_index + 2}')
                    else: return redirect('finish_quiz')
                else:
                    if choice == question.correct_answer:
                        feedback = "Correct!"
                        is_correct = True
                    else:
                        feedback = "Incorrect."
                        is_correct = False

    grid_data = []
    for idx, q_id in enumerate(q_ids):
        status = 'neutral'
        if str(q_id) in user_answers: status = 'answered'
        if q_id in flagged_ids: status = 'flagged'
        grid_data.append({'num': idx + 1, 'is_current': (idx == current_index), 'status': status})

    return render(request, 'quiz/exam_interface.html', {
        'question': question, 'current_index': current_index + 1, 'total': total,
        'grid_data': grid_data, 'selected_option': selected_option, 'is_flagged': is_flagged,
        'feedback': feedback, 'is_correct': is_correct, 'time_limit': request.session.get('time_limit', 0), 'mode': mode
    })

def finish_quiz(request):
    q_ids = request.session.get('quiz_q_ids', [])
    
    # --- SYNC FIX: Only score existing questions ---
    valid_questions = Question.objects.filter(id__in=q_ids)
    q_map = {q.id: q for q in valid_questions}
    
    user_answers = request.session.get('user_answers', {})
    score = 0
    review_data = []
    
    for q_id in q_ids:
        if q_id not in q_map: continue # Skip if deleted
        
        question = q_map[q_id]
        user_choice = user_answers.get(str(q_id))
        is_correct = (user_choice == question.correct_answer)
        if is_correct: score += 1
        
        user_text = "Skipped"
        if user_choice: user_text = getattr(question, f'option_{user_choice.lower()}')
        correct_text = getattr(question, f'option_{question.correct_answer.lower()}')

        review_data.append({
            'question': question, 'user_choice': user_choice,
            'correct_choice': question.correct_answer, 'is_correct': is_correct,
            'user_text': user_text, 'correct_text': correct_text
        })
            
    total = len(review_data)
    return render(request, 'quiz/results.html', {
        'score': score, 'total': total,
        'percent': round((score/total)*100) if total > 0 else 0,
        'message': get_random_message(), 'review_data': review_data
    })

# --- TEACHER / MANAGEMENT VIEWS (UNCHANGED) ---
@staff_member_required(login_url='/admin/login/')
def manage_questions(request):
    questions = Question.objects.select_related('topic').all().order_by('-id')
    return render(request, 'quiz/manage_list.html', {'questions': questions})

@staff_member_required(login_url='/admin/login/')
def add_question(request):
    if request.method == 'POST':
        form = QuestionForm(request.POST)
        if form.is_valid():
            question = form.save(commit=False)
            new_path = form.cleaned_data.get('new_topic_path')
            if new_path: question.topic = get_or_create_topic_from_path(new_path)
            question.save()
            return redirect('manage_questions')
    else:
        form = QuestionForm()
    return render(request, 'quiz/question_form.html', {'form': form, 'title': 'Add Question'})

@staff_member_required(login_url='/admin/login/')
def edit_question(request, question_id):
    question = get_object_or_404(Question, pk=question_id)
    if request.method == 'POST':
        form = QuestionForm(request.POST, instance=question)
        if form.is_valid():
            question = form.save(commit=False)
            new_path = form.cleaned_data.get('new_topic_path')
            if new_path: question.topic = get_or_create_topic_from_path(new_path)
            question.save()
            return redirect('manage_questions')
    else:
        form = QuestionForm(instance=question)
    return render(request, 'quiz/question_form.html', {'form': form, 'title': 'Edit Question'})

@staff_member_required(login_url='/admin/login/')
def delete_question(request, question_id):
    question = get_object_or_404(Question, pk=question_id)
    question.delete()
    return redirect('manage_questions')

@staff_member_required(login_url='/admin/login/')
def import_questions(request):
    if request.method == "POST":
        try:
            csv_file = request.FILES['file']
            if not csv_file.name.endswith('.csv'):
                messages.error(request, 'Please upload a CSV file.')
                return redirect('import_questions')
            data_set = csv_file.read().decode('UTF-8')
            io_string = io.StringIO(data_set)
            next(io_string)
            for column in csv.reader(io_string, delimiter=',', quotechar='"'):
                if len(column) < 8: continue
                parent_topic = get_or_create_topic_from_path(column[0].strip())
                Question.objects.create(
                    topic=parent_topic, text=column[1].strip(),
                    option_a=column[2].strip(), option_b=column[3].strip(),
                    option_c=column[4].strip(), option_d=column[5].strip(),
                    correct_answer=column[6].strip().upper(), explanation=column[7].strip()
                )
            messages.success(request, "Questions imported successfully!")
            return redirect('manage_questions')
        except Exception as e:
            messages.error(request, f"Error importing file: {e}")
            return redirect('import_questions')
    return render(request, 'quiz/import_form.html')