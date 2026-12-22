import time
import logging

logger = logging.getLogger('apps')


class RequestTimingMiddleware:
    """Logs any request that takes longer than 1 second."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.monotonic()
        response = self.get_response(request)
        duration = time.monotonic() - start
        if duration > 1.0:
            logger.warning(
                f'Slow request: {request.method} {request.path} '
                f'took {duration:.2f}s — status {response.status_code}'
            )
        return response


class RoleAccessMiddleware:
    """
    Lightweight middleware that stamps the role onto the request
    for use in templates and views without repeated DB hits.
    Full role enforcement is handled by decorators.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            request.user_role = request.user.role
        else:
            request.user_role = None
        return self.get_response(request)