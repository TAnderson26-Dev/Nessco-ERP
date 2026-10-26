I want you to design an AI-first diagnostic, observability, and repair-support system for an ERP-style solution built primarily with:

- SharePoint Online
- SharePoint Lists
- SharePoint Document Libraries
- Power Automate cloud flows
- SharePoint connectors
- SharePoint REST API where appropriate
- JSON payloads and metadata
- GitHub / Codespaces as the source repository for supporting code, configuration, schemas, exported flow definitions, documentation, and generated artifacts

The diagnostic system must be designed specifically so that an AI coding agent such as GitHub Copilot can diagnose and repair defects even when it has NO direct access to:

- the live SharePoint site
- the Power Automate run history
- the damaged Power Automate flows
- the originating runtime environment
- historical SharePoint state unless explicitly exported
- failed user interactions unless explicitly captured

The AI DOES have access to:

- the GitHub repository
- the diagnostic package produced by this system

Therefore the diagnostic package must act as a complete portable representation of the failure.

# PRIMARY ACCEPTANCE CRITERION

Given ONLY:

1. the GitHub repository, and
2. one diagnostic package,

an AI should be able to determine, as far as technically possible:

- what failed
- where it first failed
- when it failed
- what data entered that component
- what data exited that component
- what should have happened
- what actually happened
- what downstream failures were merely symptoms
- what configuration/environment existed at the time
- what repository files are most likely responsible
- what code/configuration should be inspected
- what changed relative to a known-good baseline
- what repair should be considered
- what regression test should prove the repair

The diagnostic tool must never pretend certainty when evidence is insufficient.

UNKNOWN is an acceptable result.

Invented certainty is not.

====================================================================
1. SYSTEM MODEL
====================================================================

The ERP transaction path conceptually resembles:

SOURCE
↓
INTAKE
↓
NORMALIZATION
↓
PROCESSOR
↓
ROUTER
↓
DESTINATION
↓
POST-PROCESSING
↓
USER INTERFACE / BUTTON / DOWNSTREAM ACTION

Possible components include:

- automated ingestion
- document intake
- metadata extraction
- processors
- routers
- reconciliation
- maintenance flows
- project creation
- requisition creation
- source document registration
- list updates
- library updates
- manual flows
- scheduled flows
- HTTP requests
- child flows
- UI buttons
- command-bar actions
- Power Apps or SharePoint UI actions if present

The diagnostic architecture must detect both:

RUNTIME FAILURE

and

LOGICAL FAILURE.

Example:

Processor executes successfully.

Power Automate reports:
Succeeded

But:

Input ProjectNumber:
09.J110052

Output ProjectNumber:
null

The diagnostic result must be:

runtimeStatus = SUCCEEDED
businessValidationStatus = FAILED

This distinction is mandatory.

====================================================================
2. GLOBAL CORRELATION AND TRACE ID
====================================================================

Every diagnostic transaction must receive a globally unique:

CorrelationId

Example:

DIAG-20261023-140533-8F74C921

Additional identifiers should be captured where available:

DiagnosticRunId
TransactionId
SourceRecordKey
SourceEventKey
FlowRunId
ParentFlowRunId
ChildFlowRunId
DocumentUniqueId
ListItemId
ProjectNumber
RequisitionNumber
SourceModified
SourceVersion
ETag
RequestId
SPRequestGuid
ClientRequestId
ActivityId

CorrelationId must be propagated through every diagnostic checkpoint possible.

Never depend solely on:

- filename
- SharePoint Item ID
- Power Automate Run ID
- timestamp

for transaction correlation.

====================================================================
3. CHECKPOINT ARCHITECTURE
====================================================================

Every significant system boundary should emit a checkpoint.

Example:

CP-001 SOURCE_DISCOVERED
CP-010 INTAKE_TRIGGERED
CP-020 INTAKE_INPUT_VALIDATED
CP-030 INTAKE_OUTPUT
CP-040 PROCESSOR_INPUT
CP-050 PROCESSOR_OUTPUT
CP-060 ROUTER_INPUT
CP-070 ROUTING_RULE_SELECTED
CP-080 DESTINATION_VALIDATED
CP-090 WRITE_ATTEMPTED
CP-100 WRITE_CONFIRMED
CP-110 READBACK_VERIFIED
CP-120 POST_PROCESSOR_COMPLETE
CP-130 UI_ACTION_VERIFIED

Each checkpoint must capture:

checkpointId
checkpointSequence
componentId
componentName
componentType
stage
timestampUTC
correlationId
runtimeStatus
businessValidationStatus
severity
expectedInput
actualInput
expectedOutput
actualOutput
validationResults
warnings
errors
previousCheckpoint
nextExpectedCheckpoint
elapsedMilliseconds
executionAttempt
isRetry
diagnosticCoverageStatus

Statuses:

PASS
FAIL
WARN
UNKNOWN
NOT_EXECUTED
NOT_APPLICABLE

UNKNOWN must never automatically become PASS.

====================================================================
4. LAST-KNOWN-GOOD / FIRST-KNOWN-BAD ENGINE
====================================================================

The diagnostic system must automatically determine:

LAST KNOWN GOOD CHECKPOINT

FIRST KNOWN BAD CHECKPOINT

Example:

CP-040 PROCESSOR_INPUT
PASS

ProjectNumber:
09.J110052

CP-050 PROCESSOR_OUTPUT
FAIL

ProjectNumber:
null

Therefore:

LastKnownGoodCheckpoint:
CP-040

FirstKnownBadCheckpoint:
CP-050

FailureBoundary:
MetadataProcessor

This concept should be one of the core outputs of the system.

====================================================================
5. FIELD-LEVEL LINEAGE
====================================================================

Track important fields throughout the transaction.

Example:

FIELD:
ProjectNumber

SOURCE:
09.J110052

INTAKE INPUT:
09.J110052

INTAKE OUTPUT:
09.J110052

PROCESSOR INPUT:
09.J110052

PROCESSOR OUTPUT:
null

ROUTER INPUT:
null

The diagnostic engine should report:

FirstMutationCheckpoint:
CP-050

MutationType:
VALUE_LOST

PreviousValue:
09.J110052

CurrentValue:
null

Where practical, field lineage should exist for all critical identifiers and routing fields.

====================================================================
6. DATA CONTRACT VALIDATION
====================================================================

Define explicit contracts between components.

Example:

INTAKE → PROCESSOR CONTRACT

Required:

CorrelationId: string
ProjectNumber: string
SourceRecordKey: string
SourceModified: datetime
DocumentName: string
DocumentUrl: string
ProcessingStatus: enum

For each field capture:

fieldName
jsonPath
required
expectedType
actualType
expectedValue
actualValue
isNull
isEmpty
validationStatus
sourceComponent
destinationComponent

Detect:

MISSING_FIELD
MISSING_VALUE
UNEXPECTED_VALUE
TYPE_MISMATCH
FORMAT_MISMATCH
VALUE_CHANGED
VALUE_TRUNCATED
DUPLICATE_VALUE
STALE_VALUE
CASE_MISMATCH
WHITESPACE_MISMATCH
ENCODING_MISMATCH
ARRAY_OBJECT_MISMATCH
BOOLEAN_STRING_MISMATCH
NUMBER_STRING_MISMATCH
INVALID_DATE
INVALID_GUID
UNEXPECTED_FIELD
SCHEMA_VERSION_MISMATCH

====================================================================
7. EXACT EXPRESSION / CONFIGURATION SNAPSHOT
====================================================================

This is extremely important for AI troubleshooting.

Where technically possible, the diagnostic package should preserve the exact configuration associated with the failing component.

Examples:

- OData filter
- REST URI
- SharePoint list internal name
- SharePoint library internal name
- field internal names
- routing expression
- condition expression
- Compose expression
- Parse JSON schema version
- expected content type
- trigger conditions
- concurrency configuration
- retry policy
- pagination configuration
- destination calculation
- variable names
- environment variables
- component configuration version

Do not record secrets.

The goal is for the AI to see:

EXPECTED ROUTER EXPRESSION:

@equals(outputs('Processor')?['ProjectType'],'Marine')

ACTUAL INPUT:

ProjectType = null

rather than only:

"Router failed."

====================================================================
8. ENVIRONMENT FINGERPRINT
====================================================================

Every diagnostic package must include a fingerprint of the environment in which the defect occurred.

Capture where available:

tenant identifier or sanitized tenant hash
site URL
site identifier
environment name
solution name
solution version
flow logical name
flow display name
flow version if available
diagnostic tool version
SharePoint list IDs
SharePoint library IDs
content type IDs
schema version
configuration version
deployment version
repository commit SHA
repository branch
build version
release version
deployment timestamp

This allows the AI to answer:

"Was this diagnostic run produced against the same code/configuration I am currently looking at?"

If repository commit information is unavailable from Power Automate, allow it to be supplied through configuration.

====================================================================
9. DEPLOYMENT / VERSION DRIFT DETECTION
====================================================================

The diagnostic system should determine whether the runtime environment appears aligned with the source repository.

Example:

RepositoryExpectedVersion:
v1.4.2

RuntimeConfigurationVersion:
v1.4.1

Result:

CONFIGURATION_DRIFT

or:

ExpectedSchemaVersion:
3

RuntimeSchemaVersion:
2

Result:

SCHEMA_VERSION_DRIFT

Version mismatch must be surfaced prominently.

The system should differentiate:

CODE DEFECT

from:

DEPLOYMENT DEFECT

where possible.

====================================================================
10. COMPONENT DEPENDENCY MAP
====================================================================

Create and maintain a machine-readable system dependency graph.

Example:

INTAKE-01
dependsOn:
SOURCE-LIBRARY-01

outputsTo:
PROC-01

PROC-01
dependsOn:
INTAKE-01

outputsTo:
ROUTER-01

ROUTER-01
dependsOn:
PROC-01

outputsTo:
ERP-PROJECTS
ERP-SOURCE-DOCUMENTS
ERP-REQUISITIONS

This should allow the AI to determine blast radius.

Example:

PROC-01 damaged

PotentiallyAffected:
ROUTER-01
ERP-PROJECTS
ERP-SOURCE-DOCUMENTS
ERP-REQUISITIONS

Represent this as JSON where practical.

====================================================================
11. SHAREPOINT STRUCTURAL VALIDATION
====================================================================

Validate:

SITE

- reachable
- expected URL
- site ID
- authenticated identity can access it

LIST / LIBRARY

- exists
- expected title
- internal identity
- GUID
- correct resource type
- accessible

COLUMNS

For each required field:

displayName
internalName
fieldType
required
readOnly
hidden
indexed
exists
expectedType
actualType

Example failure:

Expected logical field:
SourceRecordKey

Expected internal name:
SourceRecordKey

Actual:
Source_x0020_Record_x0020_Key

or:

Column not found.

Flag:

SHAREPOINT_SCHEMA_MISMATCH

Do not assume display name and internal name are equivalent.

====================================================================
12. RESPONSE-SHAPE VALIDATION
====================================================================

Every REST/API probe should validate not only HTTP status but expected response structure.

Example:

Expected:

{
  "value": [...]
}

Actual:

{
  "error": {...}
}

or:

{}

Do NOT interpret:

missing value array

as:

zero records found.

Report:

RESPONSE_SCHEMA_INVALID

ExpectedPath:
$.value

Actual:
MISSING

This is mandatory.

====================================================================
13. HTTP / CONNECTOR EVIDENCE
====================================================================

Capture where appropriate:

connectorName
operation
method
target resource
sanitized URI
request payload
request headers excluding secrets
response status code
response headers where useful
response body
duration
retry count
throttling information

Classify:

AUTHENTICATION_FAILURE
AUTHORIZATION_FAILURE
RESOURCE_NOT_FOUND
SCHEMA_MISMATCH
THROTTLING
TIMEOUT
CONNECTOR_FAILURE
INVALID_REQUEST
TRANSIENT_FAILURE
SERVICE_FAILURE
UNKNOWN

Preserve meaningful HTTP status information such as:

200
201
204
400
401
403
404
409
412
429
500
502
503
504

====================================================================
14. RETRY HISTORY
====================================================================

Do not report only final action status.

Capture:

initialAttempt
retryCount
retryPolicy
retryInterval
attemptResults

Example:

Attempt 1:
429

Attempt 2:
429

Attempt 3:
200

FinalStatus:
SUCCESS_AFTER_RETRY

That is materially different from:

CleanSuccess:
true

The AI should know when something is intermittently unhealthy.

====================================================================
15. TIMING / LATENCY ANALYSIS
====================================================================

Capture timestamps and duration for important boundaries.

Example:

Intake:
340 ms

Processor:
412 ms

Router:
85 ms

SharePoint write:
8,442 ms

Flag abnormal timing relative to configurable thresholds.

Classification examples:

NORMAL
SLOW
EXTREME_LATENCY
TIMEOUT
UNKNOWN

This may reveal:

- connector degradation
- throttling
- blocking calls
- synchronization problems
- eventual consistency problems

====================================================================
16. CONCURRENCY / RACE CONDITION EVIDENCE
====================================================================

Capture enough information to detect possible overlapping transactions.

Include:

correlationId
record key
event key
source modified timestamp
event timestamp
run start
run end
ETag
version
concurrency configuration
parallel branch information where available

Detect:

POSSIBLE_DUPLICATE_PROCESSING
CONCURRENT_UPDATE
STALE_WRITE
OUT_OF_ORDER_EVENT
VERSION_REGRESSION
COLLISION
RETRY_COLLISION

Example:

Run A:
SourceModified 14:01:03

Run B:
SourceModified 14:01:08

But B writes first and A overwrites afterward.

Result:

OUT_OF_ORDER_WRITE

====================================================================
17. IDEMPOTENCY VALIDATION
====================================================================

The tool should test whether replaying the same transaction causes damage.

Where safe:

Send identical diagnostic event twice.

Expected:

Second event:
NO-OP / IDEMPOTENT REPLAY

If second event creates duplicates:

FAIL

Classification:

IDEMPOTENCY_FAILURE

This is especially important for intake and reconciliation architecture.

====================================================================
18. ROUTER DIAGNOSTICS
====================================================================

For each routing decision capture:

routerName
routerVersion
correlationId
inputPayload
routingRulesEvaluated
ruleOrder
ruleIdentifier
ruleCondition
actualComparedValues
ruleResult
selectedRule
selectedDestination
expectedDestination
fallbackUsed

Example:

Rule:
R-17

Expected:
SupplierCode == "NESSCO"

Actual:
"NESCO"

Result:
FALSE

Fallback:
R-99

This level of evidence is required.

====================================================================
19. WRITE + READBACK VALIDATION
====================================================================

A successful write action is NOT sufficient.

For critical writes:

1. Capture intended payload.
2. Execute write.
3. Capture response.
4. Read persisted record back.
5. Compare intended vs persisted values.

Example:

SENT:
Status = PROCESSING

PERSISTED:
Status = null

Result:

READBACK_MISMATCH

Where eventual consistency is possible, allow controlled:

delay
retry
readback window

before declaring failure.

====================================================================
20. PRE-STATE AND POST-STATE
====================================================================

For update operations, capture:

BEFORE STATE

and

AFTER STATE.

Example:

Before:
Status = REVIEWED
ProjectNumber = 123

Requested change:
SourceModified only

After:
Status = PROCESSING
ProjectNumber = null

This identifies collateral damage caused by an update.

Represent unexpected field changes as:

UNINTENDED_MUTATION

====================================================================
21. BUTTON / UI ACTION DIAGNOSTICS
====================================================================

For UI-triggered functions distinguish:

BUTTON_PRESENT
BUTTON_CONFIGURATION_VALID
CLICK_ATTEMPTED
INVOCATION_RECEIVED
FLOW_TRIGGERED
PAYLOAD_RECEIVED
PROCESSING_STARTED
PROCESSING_COMPLETED
DESTINATION_UPDATED

If Power Automate cannot safely generate the user interaction automatically, support controlled manual testing.

Example:

User clicks button.

Diagnostic harness waits for:

CorrelationId = ...

If no transaction appears:

FAILURE_BOUNDARY:
UI → Trigger

If invocation appears but processor fails:

FAILURE_BOUNDARY:
Processor

Do not label every downstream failure:

BUTTON_FAILURE.

====================================================================
22. SYNTHETIC TRANSACTIONS
====================================================================

Support controlled synthetic test transactions.

Example:

DiagnosticMode:
true

CorrelationId:
...

ProjectNumber:
DIAG-TEST-001

DocumentType:
Diagnostic

ExpectedRoute:
DiagnosticDestination

Synthetic transactions must not contaminate production ERP data.

Prefer:

- dedicated diagnostic destinations
- explicit DiagnosticMode
- tagged records
- automated cleanup
- read-only probes wherever possible

====================================================================
23. CANARY TRANSACTION
====================================================================

Optionally support a lightweight permanent canary transaction.

Example:

Once per defined interval:

Synthetic health transaction enters system.

Expected route is known.

If it stops reaching expected checkpoints:

raise diagnostic alert.

The canary should be:

low volume
clearly tagged
non-destructive
isolated from real operational data

====================================================================
24. NEGATIVE TESTS
====================================================================

Do not test only the happy path.

Include controlled invalid inputs.

Examples:

missing ProjectNumber
null SourceRecordKey
invalid document type
unknown supplier
malformed date
duplicate event
stale event
missing destination

Expected behavior should be known.

Example:

Missing ProjectNumber

Expected:
REJECTED / REVIEW REQUIRED

Not:

Silent fallback route.

====================================================================
25. FAILURE CHAIN
====================================================================

Produce a time-ordered chain.

Example:

14:02:01.102
SOURCE
PASS

14:02:01.438
INTAKE
PASS

14:02:02.221
INTAKE OUTPUT
PASS

14:02:03.002
PROCESSOR INPUT
PASS

14:02:03.184
PROCESSOR OUTPUT
FAIL

ProjectNumber expected:
09.J110052

Actual:
null

14:02:03.511
ROUTER INPUT
FAIL

ProjectNumber:
null

14:02:03.822
ROUTER
WARN

Fallback route selected.

Result:

ROOT FAILURE BOUNDARY:
PROCESSOR OUTPUT

DOWNSTREAM SYMPTOM:
ROUTER FALLBACK

Do not confuse symptom with cause.

====================================================================
26. ROOT CAUSE CLASSIFICATION
====================================================================

Attempt to classify failures as:

TRIGGER_FAILURE
CONNECTION_FAILURE
AUTHENTICATION_FAILURE
AUTHORIZATION_FAILURE
RESOURCE_MISSING
SHAREPOINT_SCHEMA_MISMATCH
INPUT_SCHEMA_MISMATCH
OUTPUT_SCHEMA_MISMATCH
METADATA_LOSS
DATA_TRANSFORMATION_FAILURE
ROUTING_LOGIC_FAILURE
DESTINATION_CALCULATION_FAILURE
WRITE_FAILURE
READBACK_MISMATCH
STALE_DATA
CONCURRENCY_COLLISION
OUT_OF_ORDER_EVENT
IDEMPOTENCY_FAILURE
TIMEOUT
THROTTLING
BUTTON_TRIGGER_FAILURE
CONFIGURATION_FAILURE
DEPLOYMENT_DRIFT
VERSION_MISMATCH
CODE_LOGIC_FAILURE
UNINTENDED_MUTATION
DEPENDENCY_FAILURE
UNKNOWN

Do not force a root cause when evidence only supports a failure boundary.

====================================================================
27. CAUSAL CHAIN VS CORRELATED SYMPTOMS
====================================================================

Separate:

PRIMARY FAILURE

SECONDARY FAILURE

DOWNSTREAM SYMPTOM

UNRELATED WARNING

Example:

PRIMARY:
Processor removed ProjectNumber.

SECONDARY:
Router selected fallback.

SYMPTOM:
Document appeared in incorrect library.

WARNING:
Connector latency high.

Do not give all four equal weight.

====================================================================
28. CHANGE DETECTION / KNOWN-GOOD COMPARISON
====================================================================

Allow diagnostic runs to compare against a known-good baseline.

Compare:

CURRENT

vs

KNOWN GOOD

Detect:

field changes
schema changes
column changes
routing changes
configuration changes
component changes
flow version changes
repository commit changes
content type changes
permissions changes
dependency changes
missing checkpoints
new checkpoints
latency changes

Produce:

CHANGESET

Example:

Since last known-good run:

Router R-03 expression changed.
SharePoint field ProjectType internal name changed.
Processor version changed from 1.3.4 to 1.4.0.

This is extremely important for debugging regressions.

====================================================================
29. EXPECTED-CHANGE MANIFEST
====================================================================

Avoid treating intentional deployment changes as defects.

Allow releases to include:

ExpectedChanges.json

Example:

{
  "release": "1.4.0",
  "expectedChanges": [
    {
      "component": "Router",
      "field": "DocumentType",
      "change": "Add EngineeringDrawing route"
    }
  ]
}

The diagnostic comparator can distinguish:

EXPECTED CHANGE

from:

UNEXPECTED DRIFT

====================================================================
30. DIAGNOSTIC COVERAGE MAP
====================================================================

The tool must clearly state what it can and cannot observe.

Example:

INTAKE:
FULL

PROCESSOR:
FULL

ROUTER:
PARTIAL

BUTTON:
MANUAL_ONLY

EXTERNAL_VENDOR_SYSTEM:
UNOBSERVABLE

If a checkpoint cannot be observed:

diagnosticCoverageStatus:
GAP

Do not infer what occurred inside an unobservable component.

====================================================================
31. DATA PROVENANCE
====================================================================

Every important diagnostic value should identify where it came from.

Example:

{
  "field": "ProjectNumber",
  "value": "09.J110052",
  "source": "ProcessorInput",
  "sourceCheckpoint": "CP-040",
  "captureMethod": "ComposeOutput"
}

This allows the AI to distinguish:

OBSERVED VALUE

from:

DERIVED VALUE.

====================================================================
32. OBSERVED / DERIVED / INFERRED CLASSIFICATION
====================================================================

Every important conclusion should be tagged as:

OBSERVED
DERIVED
INFERRED
UNKNOWN

Example:

Observed:
Processor output ProjectNumber = null

Derived:
First mutation occurred between CP-040 and CP-050

Inferred:
Processor mapping expression is likely responsible

This dramatically improves AI reasoning quality.

====================================================================
33. CONFIDENCE MODEL
====================================================================

If a confidence score is produced, it must have evidence behind it.

Example:

confidence:
94

confidenceBasis:

- checkpoint before failure observed
- checkpoint after failure observed
- field lineage complete
- processor internals not observable

Do not generate arbitrary percentages.

====================================================================
34. ERROR CAPTURE
====================================================================

Use Power Automate:

Scopes
Configure Run After
result()

appropriately.

Conceptual architecture:

TRY
   diagnostic operation

CATCH
   capture failure evidence

FINALLY
   emit checkpoint

Capture actual action-level error information.

Do not rely solely on enclosing Scope status.

Capture where available:

actionName
actionType
status
statusCode
errorCode
errorMessage
inputs
outputs
startTime
endTime

====================================================================
35. SECRET SANITIZATION
====================================================================

Never export:

OAuth tokens
Authorization headers
passwords
API keys
client secrets
session tokens
connection secrets

Support configurable:

REDACT
HASH
ALLOW

policies by field.

Example:

SensitiveCustomerId

value:
[REDACTED]

hash:
SHA256(...)

This allows equality comparison without exposing data.

====================================================================
36. MACHINE-READABLE DIAGNOSTIC PACKAGE
====================================================================

Primary output must be structured for AI ingestion.

Preferred package:

/DiagnosticRun_<CorrelationId>/

manifest.json
summary.json
environment.json
versions.json
timeline.json
checkpoints.json
field-lineage.json
contracts.json
differences.json
sharepoint-schema.json
connectors.json
router-analysis.json
write-verification.json
pre-post-state.json
concurrency.json
retry-history.json
latency.json
dependencies.json
coverage.json
changes-from-baseline.json
errors.json
warnings.json
repository-map.json
regression-test.json
raw-evidence/
ai-analysis.md

If producing multiple files is impractical in Power Automate, create one master JSON file with equivalent top-level sections.

====================================================================
37. MANIFEST
====================================================================

Include:

diagnosticSchemaVersion
diagnosticEngineVersion
diagnosticRunId
correlationId
environment
site
startTimeUTC
endTimeUTC
overallStatus
testMode
repositoryCommit
deploymentVersion
runtimeConfigurationVersion
componentsTested
componentsSkipped
coveragePercentage
packageFiles

====================================================================
38. AI SUMMARY
====================================================================

summary.json should provide:

overallStatus
lastKnownGoodCheckpoint
firstKnownBadCheckpoint
suspectedComponent
failureBoundary
rootCauseClassification
confidence
confidenceBasis
affectedFields
affectedDependencies
downstreamImpact
repositorySearchTargets
recommendedNextActions

Example:

{
  "overallStatus": "FAIL",
  "lastKnownGoodCheckpoint": "CP-040",
  "firstKnownBadCheckpoint": "CP-050",
  "failureBoundary": "PROC-01",
  "rootCauseClassification": "METADATA_LOSS",
  "affectedFields": [
    "ProjectNumber"
  ],
  "repositorySearchTargets": [
    "ProjectNumber",
    "PROC-01",
    "metadata-normalizer"
  ]
}

====================================================================
39. REPOSITORY MAP
====================================================================

This is critical for repair.

Maintain mappings such as:

ComponentId:
PROC-01

ComponentName:
Metadata Processor

RepositoryPaths:

/src/processors/metadata/
/schemas/document.schema.json
/config/processors.json

SearchTokens:

ProjectNumber
SourceRecordKey
NormalizeDocument
PROC-01

If exact repository path is unknown, output likely search terms.

====================================================================
40. REPOSITORY COMMIT CORRELATION
====================================================================

Where possible record:

GitCommitSha
Branch
ReleaseTag
BuildId
DeploymentId

The AI must know whether the failing runtime corresponds to the current repository state.

Example:

RuntimeCommit:
abc123

CurrentRepoCommit:
def456

Result:

SOURCE_RUNTIME_MISMATCH

This should prevent the AI from patching code that was never actually deployed.

====================================================================
41. REPAIR HINTS
====================================================================

Do not automatically rewrite code inside Power Automate diagnostics.

But generate machine-readable repair targets.

Example:

{
  "suspectedComponent": "PROC-01",
  "affectedField": "ProjectNumber",
  "failurePattern": "VALUE_LOST",
  "repositoryPaths": [
    "/src/processors/metadata"
  ],
  "searchTokens": [
    "ProjectNumber",
    "NormalizeMetadata"
  ]
}

This accelerates AI repair without pretending the diagnostic engine knows the exact defect.

====================================================================
42. MINIMUM-CHANGE REPAIR PHILOSOPHY
====================================================================

When the AI consumes the package, instruct it to:

1. identify first failure boundary
2. identify repository files associated with that boundary
3. inspect only relevant logic first
4. make the smallest defensible repair
5. avoid unrelated refactoring
6. generate a regression test
7. rerun diagnostics
8. confirm original failure is gone
9. check for collateral regression

====================================================================
43. REGRESSION TEST GENERATION
====================================================================

Every confirmed defect should become a reusable regression case.

Example:

REG-00037

Original defect:

SourceRecordKey lost when Supplier = null.

Test input:

Supplier:
null

SourceRecordKey:
ABC123

Expected:

SourceRecordKey:
ABC123

ExpectedRoute:
...

A repaired system should accumulate a regression library.

====================================================================
44. DIAGNOSTIC SELF-TEST
====================================================================

The diagnostic engine itself can fail.

Therefore it requires internal health verification.

Examples:

Can checkpoint storage be written?

Can package generation execute?

Can schema probes run?

Can evidence files be generated?

Can sanitization execute?

Report:

DIAGNOSTIC_ENGINE_HEALTH

separately from:

ERP_SYSTEM_HEALTH

A broken diagnostic component must not cause the ERP to be reported healthy.

====================================================================
45. DIAGNOSTIC COVERAGE GAP
====================================================================

If expected checkpoint CP-060 is missing:

Do not say:

Router failed.

Instead say:

CP-050 observed.

CP-060 expected but not observed.

FailureBoundary:

Between CP-050 and CP-060

ExactCause:
UNKNOWN

CoverageGap:
true

====================================================================
46. PERFORMANCE / RESOURCE COST
====================================================================

The diagnostic architecture must account for Power Automate request usage.

Separate:

LIGHTWEIGHT PRODUCTION TELEMETRY

from:

DEEP DIAGNOSTIC MODE

Normal telemetry:

CorrelationId
checkpoint
timestamp
status
critical identifiers

Deep diagnostic:

payloads
schemas
REST calls
field diffs
readbacks
timing
dependencies
retry evidence

Avoid excessive diagnostic actions in every normal production transaction.

====================================================================
47. POWER AUTOMATE ARCHITECTURE
====================================================================

Avoid enormous deeply nested flows.

Prefer modular diagnostic components such as:

DIAG — Run Controller

DIAG — Checkpoint Writer

DIAG — Payload Validator

DIAG — Field Lineage Engine

DIAG — SharePoint Schema Probe

DIAG — Connector Probe

DIAG — Router Validator

DIAG — Destination Validator

DIAG — Write/Readback Validator

DIAG — Concurrency Analyzer

DIAG — Difference Engine

DIAG — Package Builder

DIAG — Baseline Comparator

DIAG — Sanitization Engine

DIAG — Self-Test

Use child flows where technically appropriate and supported.

Respect Power Automate platform limitations.

====================================================================
48. TEST MODES
====================================================================

MODE 1
QUICK HEALTH CHECK

MODE 2
FULL SYSTEM DIAGNOSTIC

MODE 3
END-TO-END SYNTHETIC TRANSACTION

MODE 4
EXISTING RECORD FORENSICS

MODE 5
COMPONENT TEST

MODE 6
SCHEMA AUDIT

MODE 7
ROUTER TEST

MODE 8
CONCURRENCY / IDEMPOTENCY TEST

MODE 9
BASELINE COMPARISON

MODE 10
AI SUPPORT PACKAGE

====================================================================
49. HUMAN-FACING OUTPUT
====================================================================

Alongside the machine package, provide a simple result.

Example:

SYSTEM HEALTH:
FAILED

FIRST FAILURE:
Metadata Processor

WHAT BROKE:
ProjectNumber disappeared between processor input and processor output.

LAST KNOWN GOOD:
Processor Input

DOWNSTREAM EFFECT:
Router selected fallback route.

SHAREPOINT:
Healthy

CONNECTORS:
Healthy

ENVIRONMENT DRIFT:
None detected

AI REPAIR TARGET:
/src/processors/metadata/

CONFIDENCE:
High

DIAGNOSTIC PACKAGE:
DiagnosticRun_<CorrelationId>

====================================================================
50. AI-ANALYSIS.MD
====================================================================

Produce a concise human/AI report.

Structure:

# Diagnostic Result

## Overall Status

## Environment

## Deployment Version

## Repository Commit

## Last Known Good Checkpoint

## First Known Bad Checkpoint

## Primary Failure

## Secondary Failures

## Downstream Symptoms

## Affected Fields

## Field Lineage

## SharePoint Health

## Connector Health

## Concurrency Findings

## Version / Configuration Drift

## Changes Since Known-Good

## Diagnostic Coverage Gaps

## Observed Facts

## Derived Conclusions

## Inferences

## Repository Search Targets

## Recommended Investigation

## Recommended Regression Test

====================================================================
51. EXAMPLE AI REPAIR EXPERIENCE
====================================================================

The desired end result should allow GitHub Copilot to receive something like:

FAILURE BOUNDARY:

PROC-01 Metadata Processor

LAST GOOD:

CP-040

ProjectNumber:
09.J110052

FIRST BAD:

CP-050

ProjectNumber:
null

OTHER FIELDS:
unchanged

ROUTER:
functioning correctly given invalid input

SHAREPOINT:
healthy

CONNECTORS:
healthy

VERSION DRIFT:
none

CHANGE FROM LAST GOOD DEPLOYMENT:

metadata-normalizer changed in commit abc123

REPOSITORY TARGET:

/src/processors/metadata/normalize.ts

SEARCH TOKENS:

ProjectNumber
NormalizeMetadata
SourceRecordKey

LIKELY DEFECT CLASS:

FIELD MAPPING / NULL HANDLING

Then the AI should be able to inspect a small number of files instead of searching the entire repository.

====================================================================
52. IMPLEMENTATION DELIVERABLES
====================================================================

Do NOT immediately generate one giant Power Automate flow.

First return an engineering design containing:

PHASE 1
Overall architecture

PHASE 2
Component dependency model

PHASE 3
Diagnostic registry

PHASE 4
Checkpoint architecture

PHASE 5
Correlation architecture

PHASE 6
Data contracts

PHASE 7
Field lineage model

PHASE 8
SharePoint probes

PHASE 9
Connector probes

PHASE 10
Router diagnostics

PHASE 11
Concurrency / idempotency tests

PHASE 12
Synthetic transaction design

PHASE 13
Known-good baseline system

PHASE 14
Version/deployment fingerprinting

PHASE 15
Diagnostic JSON schema

PHASE 16
Power Automate modular flow architecture

PHASE 17
AI package generation

PHASE 18
Repository mapping strategy

PHASE 19
Regression-test architecture

PHASE 20
Security / sanitization

PHASE 21
Performance / Power Automate request-cost strategy

PHASE 22
Example diagnostic package

PHASE 23
Example failure investigation

PHASE 24
How GitHub Copilot should consume the package

PHASE 25
Implementation sequence

====================================================================
FINAL DESIGN STANDARD
====================================================================

Design this as a permanent:

ERP DIAGNOSTIC ENGINE

not a temporary troubleshooting flow.

It should behave conceptually like:

FLIGHT RECORDER
+
TRANSACTION TRACER
+
SCHEMA VALIDATOR
+
CONTRACT TESTER
+
SYNTHETIC MONITOR
+
DIFF ENGINE
+
REGRESSION HARNESS
+
AI REPAIR INTERFACE

The diagnostic engine's job is not merely to detect that something is broken.

Its job is to reduce an unknown production failure into the smallest defensible failure boundary possible and export enough evidence that an AI with no live-system access can locate and repair the corresponding source/configuration in GitHub.

When evidence cannot identify an exact defect, report the narrowest supported boundary and clearly state what evidence is missing.

Never fabricate a diagnosis merely to provide an answer.