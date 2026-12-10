import re
import secrets
import unicodedata
from datetime import timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.core.mail import send_mail
from django.conf import settings
from django.utils import timezone

from .models import Profile, Skill, UserSkill, EmailVerification, SavedSearch


def _build_base_username(first_name, last_name, email=''):
    """Normalize names into a clean, URL-safe lowercase username base."""
    def _clean(value):
        ascii_val = unicodedata.normalize('NFKD', value or '').encode('ascii', 'ignore').decode('ascii')
        return re.sub(r'[^a-z0-9]+', '_', ascii_val.lower()).strip('_')

    parts = [p for p in (_clean(first_name), _clean(last_name)) if p]
    base = '_'.join(parts)
    if not base and email:
        base = _clean(email.split('@')[0])
    return (base or 'student')[:130]


def _generate_unique_username(first_name, last_name, email=''):
    """Return a guaranteed case-insensitively unique username."""
    base = _build_base_username(first_name, last_name, email)
    if not User.objects.filter(username__iexact=base).exists():
        return base
    counter = 1
    while User.objects.filter(username__iexact=f"{base}_{counter}").exists():
        counter += 1
    return f"{base}_{counter}"


VERIFICATION_EXPIRY_HOURS = 24


def _send_verification_email(user, request=None):
    """Create/refresh a one-time verification token and email the activation link.
    Returns (sent_ok, error_message)."""
    try:
        token = EmailVerification.generate_token()
        verification, created = EmailVerification.objects.get_or_create(
            user=user, defaults={'token': token}
        )
        verification.token = token
        verification.verified_at = None
        verification.created_at = timezone.now()
        verification.save()

        if request:
            domain = request.build_absolute_uri('/')[:-1]
        else:
            domain = getattr(settings, 'SITE_DOMAIN', 'http://127.0.0.1:8000')

        verify_url = f"{domain}/verify-email/{verification.token}/"
        send_mail(
            subject='Verify your CollabSpace account',
            message=(
                f"Hi {user.first_name},\n\n"
                f"Welcome to CollabSpace! Your username is @{user.username}.\n\n"
                f"Please verify your email address to activate your account:\n"
                f"{verify_url}\n\n"
                f"This link expires in {VERIFICATION_EXPIRY_HOURS} hours.\n"
                f"If you did not create this account, you can ignore this email."
            ),
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'no-reply@collabspace.local'),
            recipient_list=[user.email],
            fail_silently=False,
        )
        return True, None
    except Exception as exc:
        return False, str(exc)



def register(request):
    if request.user.is_authenticated:
        return redirect('tasks')

    if request.method == 'POST':
        first_name = request.POST.get('first_name', '').strip()
        last_name  = request.POST.get('last_name', '').strip()
        email      = request.POST.get('email', '').strip().lower()
        password   = request.POST.get('password', '')
        confirm    = request.POST.get('confirm_password', '')

        form_data = {
            'first_name': first_name,
            'last_name': last_name,
            'email': email,
        }

        if not (first_name and last_name and email and password and confirm):
            messages.error(request, 'All fields are required.')
            return render(request, 'accounts/register.html', {'form_data': form_data})

        try:
            validate_email(email)
        except ValidationError:
            messages.error(request, 'Please enter a valid email address.')
            return render(request, 'accounts/register.html', {'form_data': form_data})

        if password != confirm:
            messages.error(request, 'Passwords do not match.')
            return render(request, 'accounts/register.html', {'form_data': form_data})

        existing_user = User.objects.filter(email__iexact=email).select_related('profile').first()
        if existing_user:
            existing_profile, _ = Profile.objects.get_or_create(user=existing_user)
            if existing_user.is_active and existing_profile.is_verified:
                messages.error(request, 'This email is already registered.')
                return render(request, 'accounts/register.html', {'form_data': form_data})

            # Existing unverified signup: refresh details/password and resend verification link
            existing_user.first_name = first_name
            existing_user.last_name = last_name
            existing_user.is_active = False
            existing_user.set_password(password)
            existing_user.save()
            existing_profile.is_verified = False
            existing_profile.save(update_fields=['is_verified'])

            sent_ok, _ = _send_verification_email(existing_user, request)
            if not sent_ok:
                messages.error(
                    request,
                    'Could not send the verification email. Please check your email address or try again later.'
                )
                return render(request, 'accounts/register.html', {'form_data': form_data})

            messages.success(
                request,
                f'Verification link sent to {email}! Your username is @{existing_user.username}. '
                f'Please verify your email before logging in.'
            )
            return render(request, 'accounts/login.html', {'unverified_email': email})

        missing_requirements = []
        if len(password) < 8:
            missing_requirements.append('at least 8 characters')
        if not re.search(r'[A-Z]', password):
            missing_requirements.append('at least one capital letter (A-Z)')
        if not re.search(r'[a-z]', password):
            missing_requirements.append('at least one lowercase letter (a-z)')
        if not re.search(r'\d', password):
            missing_requirements.append('at least one number (0-9)')
        if not re.search(r'[\W_]', password):
            missing_requirements.append('at least one special symbol (!@#$%^&* etc.)')

        if missing_requirements:
            if len(missing_requirements) == 1:
                msg = f"Password requirements not met: {missing_requirements[0]} is missing."
            else:
                msg = f"Password requirements not met: {', '.join(missing_requirements[:-1])} and {missing_requirements[-1]} are missing."
            messages.error(request, msg)
            return render(request, 'accounts/register.html', {'form_data': form_data})

        base_username = _build_base_username(first_name, last_name, email)
        user = None
        for attempt in range(5):
            username = (
                _generate_unique_username(first_name, last_name, email)
                if attempt == 0
                else f"{base_username}_{secrets.token_hex(3)}"
            )
            try:
                with transaction.atomic():
                    user = User.objects.create_user(
                        username=username,
                        email=email,
                        password=password,
                        first_name=first_name,
                        last_name=last_name,
                        is_active=False,
                    )
                break
            except IntegrityError:
                continue

        if user is None:
            messages.error(request, 'Could not generate a unique username. Please try again.')
            return render(request, 'accounts/register.html', {'form_data': form_data})

        profile, _ = Profile.objects.get_or_create(user=user)
        profile.is_verified = False
        profile.save(update_fields=['is_verified'])
        sent_ok, _ = _send_verification_email(user, request)

        if not sent_ok:
            user.delete()
            messages.error(
                request,
                'Could not send verification email to that address. Please check the email and try again.'
            )
            return render(request, 'accounts/register.html', {'form_data': form_data})

        messages.success(
            request,
            f'Account created! Your username is @{user.username}. '
            f'Please click the verification link sent to {email} to activate your account.'
        )
        return render(request, 'accounts/login.html', {'unverified_email': email})

    return render(request, 'accounts/register.html')


def verify_email(request, token):
    verification = (
        EmailVerification.objects
        .filter(token=token, verified_at__isnull=True)
        .select_related('user', 'user__profile')
        .first()
    )
    if not verification or not token:
        messages.error(request, 'Invalid or already used verification link.')
        return redirect('login')

    if timezone.now() - verification.created_at > timedelta(hours=VERIFICATION_EXPIRY_HOURS):
        messages.error(request, 'This verification link has expired. Please request a new one below.')
        return render(request, 'accounts/login.html', {'unverified_email': verification.user.email})

    user = verification.user
    user.is_active = True
    user.save(update_fields=['is_active'])

    profile, _ = Profile.objects.get_or_create(user=user)
    profile.is_verified = True
    profile.save(update_fields=['is_verified'])

    verification.verified_at = timezone.now()
    verification.token = ''
    verification.save(update_fields=['verified_at', 'token'])

    messages.success(request, f'Email verified! Welcome, @{user.username}. You can now sign in.')
    return redirect('login')


def resend_verification(request):
    if request.method == 'POST':
        identifier = request.POST.get('email', '').strip()
        target_user = User.objects.filter(
            Q(email__iexact=identifier) | Q(username__iexact=identifier)
        ).select_related('profile').first() if identifier else None

        if target_user:
            profile, _ = Profile.objects.get_or_create(user=target_user)
            if target_user.is_active and profile.is_verified:
                messages.info(request, 'This account is already verified. You can sign in directly.')
            else:
                sent_ok, _ = _send_verification_email(target_user, request)
                if sent_ok:
                    messages.success(
                        request,
                        f'A new verification link has been sent to {target_user.email}.'
                    )
                else:
                    messages.error(request, 'Failed to send verification email. Please try again.')
                return render(request, 'accounts/login.html', {'unverified_email': target_user.email})
        else:
            messages.info(
                request,
                'If an unverified account matches that email, a verification link has been sent.'
            )
        return redirect('login')

    if request.user.is_authenticated:
        profile, _ = Profile.objects.get_or_create(user=request.user)
        if profile.is_verified:
            messages.info(request, 'Your account is already verified.')
        else:
            _send_verification_email(request.user, request)
            messages.success(request, 'Verification email re-sent.')
        return redirect('my_profile')

    return redirect('login')


def login_view(request):
    if request.user.is_authenticated:
        if request.user.is_superuser:
            return redirect('/admin/')
        return redirect('tasks')
    if request.method == 'POST':
        email_or_username = request.POST.get('email', '').strip()
        password          = request.POST.get('password', '')

        user = authenticate(request, username=email_or_username, password=password)

        if user:
            profile, _ = Profile.objects.get_or_create(user=user)
            if not user.is_superuser and not profile.is_verified:
                messages.error(
                    request,
                    'Your email is not verified yet. Please check your inbox or resend the verification link below.'
                )
                return render(request, 'accounts/login.html', {'unverified_email': user.email})

            login(request, user)
            if user.is_superuser:
                return redirect('/admin/')
            return redirect('tasks')

        candidate = User.objects.filter(
            Q(username__iexact=email_or_username) | Q(email__iexact=email_or_username)
        ).select_related('profile').first()
        if candidate and candidate.check_password(password):
            profile, _ = Profile.objects.get_or_create(user=candidate)
            if not candidate.is_active or not profile.is_verified:
                messages.error(
                    request,
                    'Your email is not verified yet. Please verify your email before signing in.'
                )
                return render(request, 'accounts/login.html', {'unverified_email': candidate.email})

        messages.error(request, 'Invalid email/username or password.')

    return render(request, 'accounts/login.html')


def logout_view(request):
    logout(request)
    return redirect('login')


@login_required
def my_profile(request):
    profile, created = Profile.objects.get_or_create(user=request.user)
    user_skills = UserSkill.objects.filter(user=request.user).select_related('skill')
    return render(request, 'accounts/profile.html', {
        'profile':     profile,
        'user_skills': user_skills,
        'is_own':      True,
    })


@login_required
def user_profile(request, username):
    viewed_user = get_object_or_404(User, username=username)
    profile, created = Profile.objects.get_or_create(user=viewed_user)
    user_skills = UserSkill.objects.filter(user=viewed_user).select_related('skill')
    return render(request, 'accounts/profile.html', {
        'profile':     profile,
        'user_skills': user_skills,
        'is_own':      False,
        'viewed_user': viewed_user,
    })


def _attach_custom_skills(raw_text, user):
    """Parse comma-separated custom skill names, preventing duplicate additions."""
    added = []
    already_exists = []
    seen_ids = set()
    for part in (raw_text or '').split(','):
        name = ' '.join(part.split())
        if not name:
            continue
        skill, _ = Skill.get_or_create_ci(name, category='others')
        if skill.id in seen_ids:
            continue
        seen_ids.add(skill.id)
        _, created = UserSkill.objects.get_or_create(
            user=user, skill=skill, defaults={'proficiency': 'beginner'}
        )
        if created:
            added.append(skill)
        else:
            already_exists.append(skill)
    return added, already_exists


@login_required
def add_skills(request):
    categories  = Skill.CATEGORY_CHOICES
    all_skills  = Skill.objects.all().order_by('category', 'name')
    user_skills = UserSkill.objects.filter(user=request.user)
    user_skill_ids = list(user_skills.values_list('skill_id', flat=True))
    user_skill_prof = {us.skill_id: us.proficiency for us in user_skills}

    profile, created = Profile.objects.get_or_create(user=request.user)

    if request.method == 'POST':
        if request.POST.get('action') == 'add_custom_skill':
            added, already_exists = _attach_custom_skills(
                request.POST.get('custom_skill', ''), request.user
            )
            if not added and not already_exists:
                return JsonResponse({'ok': False, 'error': 'Please enter at least one skill name.'}, status=400)
            return JsonResponse({
                'ok': True,
                'added': [{'id': s.id, 'name': s.name, 'category': s.category} for s in added],
                'already_exists': [{'id': s.id, 'name': s.name, 'category': s.category} for s in already_exists],
            })

        request.user.first_name = request.POST.get('first_name', request.user.first_name)
        request.user.last_name = request.POST.get('last_name', request.user.last_name)
        request.user.save()

        profile.department = request.POST.get('department')
        profile.program = request.POST.get('program')

        sem = request.POST.get('semester')
        if sem and sem.isdigit():
            profile.semester = int(sem)

        profile.bio = request.POST.get('bio', '')
        profile.github = request.POST.get('github', '')
        profile.linkedin = request.POST.get('linkedin', '')
        profile.looking_for = request.POST.get('looking_for')
        profile.availability = request.POST.get('availability')
        profile.batch = request.POST.get('batch', profile.batch)

        if 'photo' in request.FILES:
            profile.photo = request.FILES['photo']

        if 'id_card' in request.FILES:
            profile.id_card = request.FILES['id_card']
            profile.is_id_verified = False  # re-upload needs re-approval

        profile.save()

        UserSkill.objects.filter(user=request.user).delete()
        skill_ids = request.POST.getlist('skills')
        for sid in skill_ids:
            if sid and sid.isdigit():
                skill = get_object_or_404(Skill, id=int(sid))
                UserSkill.objects.get_or_create(
                    user=request.user, skill=skill, defaults={'proficiency': 'beginner'}
                )

        added_custom, dup_custom = _attach_custom_skills(request.POST.get('custom_skill', ''), request.user)

        if dup_custom and not added_custom:
            dup_names = ', '.join(s.name for s in dup_custom)
            messages.warning(request, f'Profile saved! Already in your skills (not duplicated): {dup_names}.')
        elif dup_custom:
            dup_names = ', '.join(s.name for s in dup_custom)
            messages.success(request, f'Profile and skills updated! (Skipped duplicate: {dup_names})')
        else:
            messages.success(request, 'Profile and skills updated!')
        return redirect('add_skills')

    return render(request, 'accounts/add_skills.html', {
        'categories':      categories,
        'all_skills':      all_skills,
        'user_skill_ids':  user_skill_ids,
        'user_skill_prof': user_skill_prof,
        'profile':         profile,
        'departments':     Profile.DEPARTMENT_CHOICES,
        'programs':        Profile.PROGRAM_CHOICES,
        'semesters':       Profile.SEMESTER_CHOICES,
        'looking_fors':    Profile.LOOKING_FOR,
        'availabilities':  Profile.AVAILABILITY,
    })


@login_required
def seniors(request):
    search   = request.GET.get('search', '').strip()
    semester = request.GET.get('semester', '').strip()
    batch    = request.GET.get('batch', '').strip()

    seniors_qs = Profile.objects.filter(
        semester__in=[6, 7, 8]
    ).exclude(
        user=request.user
    ).select_related('user')

    if search:
        seniors_qs = seniors_qs.filter(
            Q(user__first_name__icontains=search) |
            Q(user__last_name__icontains=search) |
            Q(user__username__icontains=search)
        )

    if semester:
        seniors_qs = seniors_qs.filter(semester=semester)

    if batch:
        seniors_qs = seniors_qs.filter(batch__iexact=batch)

    seniors_qs = seniors_qs[:20]

    return render(request, 'accounts/seniors.html', {
        'seniors':  seniors_qs,
        'search':   search,
        'semester': semester,
        'batch':    batch,
    })

