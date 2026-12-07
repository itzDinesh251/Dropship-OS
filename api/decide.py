# Vercel serverless function — thin shim over trendscout.web.handle().
# On-page Approve/Reject decisions: updates state + mirrors to the review sheet.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from trendscout.web import VercelHandler  # noqa: E402


class handler(VercelHandler):
    route = "decide"
    methods = ("POST",)
