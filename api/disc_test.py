# Vercel serverless function — thin shim over trendscout.web.handle().
# "Discovery-only test": stage 1 (discovery) + stage 2 (scoring) ONLY —
# no supplier sourcing, no review-store writes, no import/sync.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from trendscout.web import VercelHandler  # noqa: E402


class handler(VercelHandler):
    route = "disc_test"
    methods = ("POST",)
