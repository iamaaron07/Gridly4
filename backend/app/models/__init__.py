"""SQLAlchemy ORM models. Importing this package registers every table on Base.metadata."""
from app.models.user import Role, User  # noqa: F401
from app.models.community import Building, Community, CommunityMembership  # noqa: F401
from app.models.energy import (  # noqa: F401
    Battery,
    BatteryReading,
    ConsumptionRecord,
    EnergyMeter,
    EnergyReading,
    GenerationRecord,
    SolarSystem,
)
from app.models.forecast import Forecast, ForecastEvaluation  # noqa: F401
from app.models.market import (  # noqa: F401
    EnergyRequirement,
    MarketplaceOffer,
    SettlementRecord,
    Trade,
    TradeProposal,
    TradeStatusEvent,
    TradeVerification,
)
from app.models.finance import (  # noqa: F401
    CarbonCalculation,
    EmissionFactor,
    FinancialRecord,
    PricingConfiguration,
)
from app.models.system import (  # noqa: F401
    AuditLog,
    BlockchainTransaction,
    IntegrationConfig,
    Notification,
)
