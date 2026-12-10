from .models import Message


def unread_messages(request):
    if request.user.is_authenticated:
        unread_qs = (
            Message.objects
            .filter(receiver=request.user, is_read=False)
            .select_related('sender')
            .order_by('-sent_at')
        )
        unread_notifications = []
        seen_senders = set()
        for msg in unread_qs:
            if msg.sender_id in seen_senders:
                continue
            seen_senders.add(msg.sender_id)
            sender_name = f"{msg.sender.first_name} {msg.sender.last_name}".strip() or msg.sender.username
            unread_notifications.append({
                'username': msg.sender.username,
                'sender_name': sender_name,
            })
            if len(unread_notifications) >= 3:
                break
        return {
            'unread_count': unread_qs.count(),
            'unread_notifications': unread_notifications,
        }
    return {'unread_count': 0, 'unread_notifications': []}
