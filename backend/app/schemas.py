from typing import Any, Dict, List, Optional, Literal, Union
from pydantic import AliasChoices, BaseModel, Field


class ResourceStock(BaseModel):
    water: int = Field(ge=0)
    food: int = Field(ge=0)
    medical: int = Field(ge=0)


class Zone(BaseModel):
    id: str
    name: str
    shortName: str
    lat: float
    lng: float
    population: int = Field(ge=0)
    severity: Literal["Critical", "High", "Medium", "Low"]
    severityScore: int = Field(ge=0, le=100)
    vulnerability: str
    vulnerabilityScore: int = Field(ge=0, le=100)
    accessScore: int = Field(ge=0, le=100)
    radius: int = Field(gt=0)
    waterDepthM: float = Field(ge=0)
    notes: str = ""


class Warehouse(BaseModel):
    id: str
    name: str
    location: str
    lat: float
    lng: float
    active: bool
    stock: ResourceStock


class Road(BaseModel):
    id: str
    from_: str = Field(alias="from")
    to: str
    label: str
    open: bool
    distanceKm: float = Field(gt=0)

    model_config = {"populate_by_name": True}


class Alert(BaseModel):
    id: str
    severity: Literal["Critical", "High", "Medium", "Low"]
    zoneId: Optional[str] = None
    title: str
    detail: str
    timestamp: str


class ScenarioSummary(BaseModel):
    id: str
    title: str
    basinName: str


class ScenarioResponse(BaseModel):
    id: str
    title: str
    basinName: str
    updatedAt: str
    simulationNotice: str
    isSimulated: bool = True
    mapCenter: List[float]
    mapZoom: int
    zones: List[Zone]
    warehouses: List[Warehouse]
    roads: List[Road]
    alerts: List[Alert]
    availableScenarios: List[ScenarioSummary] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str
    version: str
    timestamp: str
    simulationMode: bool = True
    supabaseConfigured: bool
    supabaseStatus: str
    geminiConfigured: bool


class PlanRequest(BaseModel):
    scenario_id: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("scenario_id", "scenarioId"),
    )
    goal: str = Field(
        default="Generate coordinated flood relief response plan",
        max_length=500,
    )
    days: int = Field(default=2, ge=1, le=14)
    reserveRatio: float = Field(default=0.0833, ge=0.0, le=0.5)


class PriorityFactors(BaseModel):
    severity: int = Field(ge=0, le=100)
    population: int = Field(ge=0, le=100)
    vulnerability: int = Field(ge=0, le=100)
    access: int = Field(ge=0, le=100)


class PlanZone(BaseModel):
    id: str
    name: str
    population: int = Field(ge=0)
    severity: str
    vulnerability: str
    score: int = Field(ge=0, le=100)
    rank: int = Field(ge=1)
    confidence: int = Field(ge=0, le=100)
    factors: PriorityFactors
    reasons: List[str]
    need: ResourceStock
    allocated: ResourceStock
    shortage: ResourceStock
    warehouse: str
    usedWarehouses: List[str] = Field(default_factory=list)
    sourceByResource: Dict[str, str] = Field(default_factory=dict)
    primaryRoadId: Optional[str] = None
    route: str
    routeOpen: bool
    etaMinutes: Optional[int] = None
    deliveryStatus: str


class VerificationCheck(BaseModel):
    name: str
    passed: bool
    detail: str


class VerificationResult(BaseModel):
    passed: bool
    checks: List[VerificationCheck]
    issues: List[str]
    inaccessibleZones: List[str]


class PlanMetrics(BaseModel):
    warehouses: int = Field(ge=0)
    routes: int = Field(ge=0)
    totalRoads: int = Field(ge=0)
    inaccessibleZonesCount: int = Field(default=0, ge=0)
    waterInventory: int = Field(ge=0)
    foodInventory: int = Field(ge=0)
    medicalInventory: int = Field(ge=0)
    emergencyReserveWater: int = Field(ge=0)
    totalAllocatedWater: int = Field(ge=0)
    totalAllocatedFood: int = Field(ge=0)
    totalAllocatedMedical: int = Field(ge=0)
    totalWaterNeed: int = Field(ge=0)
    totalFoodNeed: int = Field(ge=0)
    totalMedicalNeed: int = Field(ge=0)
    totalWaterShortage: int = Field(ge=0)


class PlanObject(BaseModel):
    id: str
    scenarioId: str
    name: str
    status: str
    goal: str
    generatedAt: str
    simulationNotice: str
    isSimulated: bool = True
    aiUsed: bool = False
    engineMode: str = "deterministic"
    zones: List[PlanZone]
    metrics: PlanMetrics
    fairness: Dict[str, Any]
    verification: VerificationResult
    inaccessibleZones: List[str] = Field(default_factory=list)
    report: str


class PlanResponse(BaseModel):
    plan: PlanObject
    priorities: Dict[str, Any]
    demand: Dict[str, Any]
    allocation: Dict[str, Any]
    routes: Dict[str, Any]
    fairness: Dict[str, Any]
    verification: VerificationResult
    coordinator: Optional[Dict[str, Any]] = None
    trace: List[Dict[str, Any]] = Field(default_factory=list)
    aiUsed: bool = False
    fallbackUsed: bool = False
    fallbackReason: Optional[str] = None
    retriesUsed: int = 0


class ApproveRequest(BaseModel):
    planId: str
    decision: Literal["Approved", "Changes Requested", "Rejected"] = "Approved"
    notes: str = Field(default="", max_length=500)
    reviewer: str = Field(default="Authorised Human Operator (Simulated)", max_length=120)


class ApproveResponse(BaseModel):
    ok: bool
    approvalId: str
    planId: str
    status: str
    approvedAt: str
    reviewer: str
    notes: str


class AgentRunRequest(BaseModel):
    scenario_id: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("scenario_id", "scenarioId"),
    )
    goal: str = Field(
        default="Prepare a coordinated relief plan for the flood scenario",
        min_length=1,
        max_length=500,
    )
    changes: List[Dict[str, Any]] = Field(default_factory=list)
    baseline_run_id: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("baseline_run_id", "baselineRunId"),
    )


class AgentTraceStep(BaseModel):
    step: int
    agent: str
    tool: Optional[str] = None
    arguments: Dict[str, Any] = Field(default_factory=dict)
    observation: str = ""
    note: str = ""
    noteSource: Optional[Literal["model", "system"]] = None
    status: Literal["done", "failed", "retried"]
    duration_ms: int = 0
    agentDurationMs: Optional[int] = None
    timestamp: str
    review_round: Optional[int] = None


class DiffEntry(BaseModel):
    zoneId: str
    zoneName: str
    field: str
    from_: Union[str, int, float] = Field(alias="from")
    to: Union[str, int, float]
    direction: str

    model_config = {"populate_by_name": True}


class AgentRunResponse(BaseModel):
    run_id: str
    status: str
    step_plan: str = ""
    trace: List[AgentTraceStep] = Field(default_factory=list)
    review_rounds: List[Dict[str, Any]] = Field(default_factory=list)
    plan: Optional[PlanObject] = None
    fairness: Dict[str, Any] = Field(default_factory=dict)
    verification: Optional[VerificationResult] = None
    report: str = ""
    weather: Dict[str, Any] = Field(default_factory=dict)
    river_discharge: Optional[Dict[str, Any]] = None
    degraded: bool = False
    message: str = ""
    started_at: Optional[str] = None
    elapsed_seconds: Optional[int] = None
    baseline_summary: Optional[Dict[str, Any]] = None
    diff: Optional[List[DiffEntry]] = None
    facts: Optional[List[str]] = None
    explanation: Optional[str] = None
    change_detection: Optional[Dict[str, Any]] = None
    approval_state: Optional[Dict[str, Any]] = None


class AgentRunSummary(BaseModel):
    id: str
    goal: str
    scenario: str
    status: str
    created_at: str
    degraded: bool
    verification_passed: bool
    approval_status: str = "pending"
    dispatched: bool = False


class RunApprovalRequest(BaseModel):
    decision: Literal["approve", "reject", "request_changes"]
    note: str = Field(default="", max_length=500)
    approver_name: str = Field(min_length=1, max_length=100)


class RevokeApprovalRequest(BaseModel):
    approver_name: str = Field(default="Authorised Operator", min_length=1, max_length=100)
    note: str = Field(default="", max_length=500)


class AuditExportRequest(BaseModel):
    actor: str = Field(default="Authorised Operator", min_length=1, max_length=100)
    format: str = Field(default="markdown", max_length=30)


class WhatIfRequest(BaseModel):
    scenario_id: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("scenario_id", "scenarioId"),
    )
    changes: List[Dict[str, Any]] = Field(default_factory=list)
    closedRoadId: Optional[str] = None
    disableW2: Optional[bool] = None
    raiseZoneASeverity: Optional[bool] = None
    waterReductionPct: Optional[float] = Field(default=None, ge=0, le=60)
    basePlan: Optional[Dict[str, Any]] = None


class WhatIfResponse(BaseModel):
    oldPlan: Dict[str, Any]
    newPlan: PlanObject
    diff: List[DiffEntry]
    facts: List[str]
    verification: VerificationResult
    explanation: str
