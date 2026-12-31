from app.schemas.transport_models import RoutePlan


class RouteScorer:
    """Picks the route to use out of a provider's candidates."""

    @staticmethod
    def best(candidates: list[RoutePlan]) -> RoutePlan:
        # Deterministic across providers; fewer transfers wins a tie.
        return min(candidates, key=lambda plan: (plan.duration_minutes, plan.transfer_count))
