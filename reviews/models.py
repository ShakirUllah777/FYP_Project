from django.db import models
from django.contrib.auth.models import User
from posts.models import Post


class Report(models.Model):
    """User-submitted report used for the moderation queue. Can flag a
    user and, optionally, a specific post."""

    REASON_CHOICES = [
        ('spam',         'Spam or misleading'),
        ('harassment',   'Harassment or abusive behaviour'),
        ('scam',         'Scam / non-payment for a paid task'),
        ('fake_profile', 'Fake profile or impersonation'),
        ('inappropriate', 'Inappropriate content'),
        ('other',        'Other'),
    ]
    STATUS_CHOICES = [
        ('open',      'Open'),
        ('reviewing', 'Under Review'),
        ('resolved',  'Resolved'),
        ('dismissed', 'Dismissed'),
    ]

    reporter      = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reports_filed')
    reported_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reports_against')
    post          = models.ForeignKey(Post, on_delete=models.SET_NULL, null=True, blank=True)
    reason        = models.CharField(max_length=20, choices=REASON_CHOICES)
    details       = models.TextField(max_length=1000, blank=True)
    status        = models.CharField(max_length=10, choices=STATUS_CHOICES, default='open')
    admin_notes   = models.TextField(blank=True)
    created_at    = models.DateTimeField(auto_now_add=True)
    resolved_at   = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'core_report'
        ordering = ['-created_at']

    def __str__(self):
        return f"Report #{self.pk}: {self.reported_user.username} ({self.get_reason_display()})"
