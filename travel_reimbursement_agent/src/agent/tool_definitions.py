TOOL_DEFINITIONS = [
    {
        "name": "policy_lookup",
        "description": (
            "Search the Acme Corporation travel policy document for rules and limits "
            "relevant to a specific expense category and query. Returns matching policy "
            "sections including limits, requirements, and exceptions. Call this for each "
            "expense category present in the claim."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "description": (
                        "Expense category to look up. One of: flight, hotel, meals, "
                        "transport, other, general"
                    ),
                },
                "query": {
                    "type": "string",
                    "description": (
                        "Specific question or keyword to search for in the policy. "
                        "Examples: 'business class limits', 'receipt requirements', "
                        "'per diem tier1', 'duplicate claim rule'"
                    ),
                },
            },
            "required": ["category", "query"],
        },
    },
    {
        "name": "receipt_completeness_check",
        "description": (
            "Check whether all submitted receipts have the required fields and are "
            "marked as attached. Returns a per-receipt completeness report and a list "
            "of incomplete receipts that may need to be flagged as missing documents."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "receipts": {
                    "type": "array",
                    "description": (
                        "List of receipt metadata objects from the claim. Each object "
                        "should have receipt_id, category, date, amount, vendor, and "
                        "attachment_status fields."
                    ),
                    "items": {"type": "object"},
                }
            },
            "required": ["receipts"],
        },
    },
    {
        "name": "per_diem_limit_checker",
        "description": (
            "Validate each expense item against the corporate per-diem daily limits "
            "for the given destination tier. Returns the approved and excess amounts "
            "per item. Pass per-day amounts (e.g., hotel nightly rate, daily meal spend). "
            "For multi-day items, break them into individual day entries before passing."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "description": (
                        "List of expense items. Each item needs: category (flight/hotel/"
                        "meals/transport/other), amount (per-day or per-trip amount), "
                        "date, and optionally description."
                    ),
                    "items": {"type": "object"},
                },
                "destination_tier": {
                    "type": "string",
                    "enum": ["tier1", "tier2", "tier3"],
                    "description": (
                        "City cost tier from the claim. tier1=major global cities "
                        "(NYC, London, Singapore), tier2=regional cities (Chicago, Austin), "
                        "tier3=all other/smaller cities."
                    ),
                },
            },
            "required": ["items", "destination_tier"],
        },
    },
    {
        "name": "duplicate_detector",
        "description": (
            "Check whether this employee has already submitted a claim covering the "
            "same travel dates. Returns whether a duplicate exists and the conflicting "
            "claim IDs. Always call this tool to prevent duplicate reimbursements."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "employee_id": {
                    "type": "string",
                    "description": "The employee's unique identifier from the claim.",
                },
                "trip_start": {
                    "type": "string",
                    "description": "Trip start date in YYYY-MM-DD format.",
                },
                "trip_end": {
                    "type": "string",
                    "description": "Trip end date in YYYY-MM-DD format.",
                },
            },
            "required": ["employee_id", "trip_start", "trip_end"],
        },
    },
    {
        "name": "approval_threshold_check",
        "description": (
            "Determine whether the claim total requires senior approval beyond the "
            "employee's self-approval limit. Returns the required approver level "
            "(self/manager/director/vp/board) based on the approval matrix."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "total_amount": {
                    "type": "number",
                    "description": "Total approved claim amount in USD after any per-diem deductions.",
                },
                "employee_level": {
                    "type": "string",
                    "enum": ["junior", "senior", "manager", "director", "vp"],
                    "description": "Employee seniority level from the claim.",
                },
            },
            "required": ["total_amount", "employee_level"],
        },
    },
]
