"""One module per hiring platform (Greenhouse, Lever, Ashby, SmartRecruiters, Workday)."""

from jobagents.domain.models import AtsName
from jobagents.integrations.ats.ashby import Ashby
from jobagents.integrations.ats.base import Connector, make_client
from jobagents.integrations.ats.greenhouse import Greenhouse
from jobagents.integrations.ats.lever import Lever
from jobagents.integrations.ats.smartrecruiters import SmartRecruiters
from jobagents.integrations.ats.workday import Workday

__all__ = ["Connector", "get_connector", "make_client"]

_CONNECTORS: dict[str, Connector] = {
    "greenhouse": Greenhouse(),
    "lever": Lever(),
    "ashby": Ashby(),
    "smartrecruiters": SmartRecruiters(),
    "workday": Workday(),
}


def get_connector(ats: AtsName) -> Connector:
    """The connector for a hiring platform. Raises KeyError for one we don't support."""
    return _CONNECTORS[ats]
