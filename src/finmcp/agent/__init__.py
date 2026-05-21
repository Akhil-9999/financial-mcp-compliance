"""The LangGraph compliance agent and its supporting components.

Import directly from the submodules, e.g.::

    from finmcp.agent.graph import ComplianceAgent
    from finmcp.agent.relevance_filter import RelevanceFilter

Submodules are kept independently importable: ``relevance_filter`` has no heavy
dependencies, so tools like the benchmark can use it without pulling in LangGraph.
"""
