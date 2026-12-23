from django.core.cache import cache
from django.db import transaction


def get_lessons_cache_key(course_id):
    return f"course:lessons:{course_id}"


def get_assignments_cache_key(course_id):
    return f"course:assignments:{course_id}"


def invalidate_lessons_cache(*course_ids):
    keys = [get_lessons_cache_key(cid) for cid in set(course_ids) if cid is not None]
    if keys:
        transaction.on_commit(lambda: cache.delete_many(keys))


def invalidate_assignments_cache(*course_ids):
    keys = [get_assignments_cache_key(cid) for cid in set(course_ids) if cid is not None]
    if keys:
        transaction.on_commit(lambda: cache.delete_many(keys))


def invalidate_course_related_cache(course_id):
    keys = [
        get_lessons_cache_key(course_id),
        get_assignments_cache_key(course_id),
    ]
    transaction.on_commit(lambda: cache.delete_many(keys))