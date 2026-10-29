class CircuitsGreetingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        # Check if the request belongs to the circuits_profiling app
        if request.resolver_match and request.resolver_match.app_name == 'circuits_profiling':
            response["X-Greeting"] = "Syempre, ikaw lang <3"

        return response