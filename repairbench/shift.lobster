name: costume-clinic
args:
  python:
    default: python3
  closed:
    required: true
steps:
  - id: roster
    command: '"$LOBSTER_ARG_PYTHON" -IB bench.py brief'
  - id: plans
    command: '"$LOBSTER_ARG_PYTHON" -IB bench.py plan'
    stdin: $roster.json
  - id: standby
    command: '"$LOBSTER_ARG_PYTHON" -IB bench.py check'
    stdin: $plans.json
    approval: "Use D at 11:00 for the extra patch?"
  - id: release
    command: '"$LOBSTER_ARG_PYTHON" -IB bench.py recheck'
    stdin: $standby.json
    condition: $standby.approved
