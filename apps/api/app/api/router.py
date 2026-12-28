from fastapi import APIRouter

from app.api.areas import router as areas_router
from app.api.auth import router as auth_router
from app.api.blocks import router as blocks_router
from app.api.goals import goals_router, rules_router
from app.api.habits import router as habits_router
from app.api.journal import router as journal_router
from app.api.meals import router as meals_router
from app.api.notifications import router as notifications_router
from app.api.results import growth_router, progress_router
from app.api.routines import router as routines_router
from app.api.tasks import router as tasks_router
from app.api.today import router as today_router
from app.api.week import router as week_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(areas_router)
api_router.include_router(habits_router)
api_router.include_router(journal_router)
api_router.include_router(goals_router)
api_router.include_router(rules_router)
api_router.include_router(tasks_router)
api_router.include_router(today_router)
api_router.include_router(week_router)
api_router.include_router(blocks_router)
api_router.include_router(progress_router)
api_router.include_router(growth_router)
api_router.include_router(routines_router)
api_router.include_router(meals_router)
api_router.include_router(notifications_router)
