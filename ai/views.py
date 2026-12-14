import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, StreamingHttpResponse
from django.views.decorators.http import require_POST

from . import chat


@login_required(login_url='login')
@require_POST
def chat_api(request):
    try:
        data = json.loads(request.body)
    except ValueError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    message = data.get('message')
    if not isinstance(message, str) or not message.strip():
        return JsonResponse({'error': 'Message is required'}, status=400)

    # Newline-delimited JSON so the widget can show the answer as it is generated
    events = (json.dumps(event) + '\n' for event in chat.stream_reply(message, data.get('history')))
    response = StreamingHttpResponse(events, content_type='application/x-ndjson')
    response['X-Accel-Buffering'] = 'no'  # stop nginx buffering the stream in production
    return response
