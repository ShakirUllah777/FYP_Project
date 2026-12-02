from django.shortcuts import render


def home(request):
    return render(request, 'pages/home.html')


def _render_legal(request, active_tab, title, subtitle, updated, sections):
    return render(request, 'pages/legal.html', {
        'active_tab': active_tab,
        'page_title': title,
        'page_subtitle': subtitle,
        'last_updated': updated,
        'sections': sections,
    })


def privacy_policy(request):
    sections = [
        {
            'heading': '1. Information We Collect',
            'body': (
                'CollabSpace collects only the information you provide when registering and using the platform, '
                'including your name, university email address, academic details (department, program, semester, batch), '
                'skills, project posts, direct messages, and any optional profile photo, student ID card, or resume you upload.'
            ),
        },
        {
            'heading': '2. How We Use Your Information',
            'body': (
                'Your profile, skills, and posts are used to match you with relevant Final Year Project (FYP) teammates, '
                'paid tasks, communities, and team workspaces. When you use AI features (AI Suggester, Chatbot, or AI Resume Extractor), '
                'only the text you submit for that action is processed to generate your result.'
            ),
        },
        {
            'heading': '3. Visibility & Data Sharing',
            'body': (
                'Your profile, listed skills, and open posts are visible to registered CollabSpace users, and posts shared via '
                'public links (/p/<id>/) are viewable publicly. We never sell your personal data to third parties.'
            ),
        },
        {
            'heading': '4. Data Security & Account Requests',
            'body': (
                'Passwords are stored securely using Django hashing, and moderation tools are available to report abuse. '
                'To request updates or deletion of your account data, contact the CollabSpace team at '
                'shakir.turk777@gmail.com or mufti.muneeb9699@gmail.com.'
            ),
        },
    ]
    return _render_legal(
        request,
        active_tab='privacy',
        title='Privacy Policy',
        subtitle='How CollabSpace collects, uses, and protects student data.',
        updated='December 2026',
        sections=sections,
    )


def terms_of_service(request):
    sections = [
        {
            'heading': '1. Eligibility & Accounts',
            'body': (
                'CollabSpace is built for university students collaborating on Final Year Projects (FYPs) and academic or freelance tasks. '
                'You agree to provide accurate academic details and are responsible for keeping your account credentials secure.'
            ),
        },
        {
            'heading': '2. Acceptable Use & Conduct',
            'body': (
                'Users must interact respectfully across posts, communities, team workspaces, and direct messages. '
                'Spam, harassment, impersonation, scams, or uploading malicious files are strictly prohibited and may result in '
                'moderation action or account removal.'
            ),
        },
        {
            'heading': '3. Projects, Paid Tasks & Endorsements',
            'body': (
                'CollabSpace helps students discover collaborators and manage workspaces, milestones, and reviews. '
                'Any payment agreements for Paid Tasks are made directly between the participating students; CollabSpace does not '
                'process payments or act as an escrow agent.'
            ),
        },
        {
            'heading': '4. Content Ownership',
            'body': (
                'You retain ownership of the project descriptions, resumes, and workspace files you upload. '
                'By posting on CollabSpace, you grant the platform permission to display your public post and profile information '
                'to help other students collaborate with you.'
            ),
        },
    ]
    return _render_legal(
        request,
        active_tab='terms',
        title='Terms of Service',
        subtitle='Guidelines and responsibilities for using CollabSpace.',
        updated='December 2026',
        sections=sections,
    )


def cookie_policy(request):
    sections = [
        {
            'heading': '1. What Cookies We Use',
            'body': (
                'CollabSpace uses strictly necessary first-party cookies required for the website to function securely—specifically '
                'Django session cookies (to keep you signed in) and CSRF protection tokens (to protect forms and API requests).'
            ),
        },
        {
            'heading': '2. No Advertising or Tracking Cookies',
            'body': (
                'We do not use third-party advertising trackers or sell browsing profiles. '
                'Essential cookies are only used to remember your active login session and security state.'
            ),
        },
        {
            'heading': '3. Managing Cookies',
            'body': (
                'You can clear or block cookies in your browser settings at any time. Please note that disabling essential session '
                'or CSRF cookies will prevent logging in, creating posts, or sending messages on CollabSpace.'
            ),
        },
    ]
    return _render_legal(
        request,
        active_tab='cookies',
        title='Cookie Policy',
        subtitle='How essential cookies keep your CollabSpace session secure.',
        updated='December 2026',
        sections=sections,
    )
