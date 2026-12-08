"""One module per hiring platform (Greenhouse, Lever, Ashby, SmartRecruiters, Workday)."""

from jobagents.domain.models import AtsName
from jobagents.ingestion.connectors.ashby import Ashby
from jobagents.ingestion.connectors.base import Connector, make_client
from jobagents.ingestion.connectors.greenhouse import Greenhouse
from jobagents.ingestion.connectors.lever import Lever
from jobagents.ingestion.connectors.smartrecruiters import SmartRecruiters
from jobagents.ingestion.connectors.workday import Workday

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
