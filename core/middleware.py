"""Protect every module URL with the same read-access rule as its portal card."""

from django.core.exceptions import PermissionDenied
from django.utils.deprecation import MiddlewareMixin

from .modules import can_access_module, module_for_view


class ModuleAccessMiddleware(MiddlewareMixin):
    def process_view(self, request, view_func, view_args, view_kwargs):
        key = module_for_view(view_func)
        if key and request.user.is_authenticated and not can_access_module(request.user, key):
            raise PermissionDenied("Your account has not been assigned access to this module.")
