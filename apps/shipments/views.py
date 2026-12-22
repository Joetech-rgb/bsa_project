"""
Public shipment tracking views.
No login required — anyone with a tracking number can check their shipment.
"""
import logging
from django.shortcuts import render, get_object_or_404
from django.views.decorators.cache import cache_page
from django.views.decorators.http import require_http_methods
from django.utils.decorators import method_decorator
from django.views import View
from .models import Shipment

logger = logging.getLogger('apps.shipments')


