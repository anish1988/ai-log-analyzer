"""
LangGraph AI Analysis Workflow.

Step 3.10

This workflow connects:

    1. Prepare selected errors
    2. Build embedding text
    3. Generate embedding
    4. Retrieve similar historical issues
    5. Run RAG decision engine
    6. Reuse historical resolution OR run LLM analysis
    7. Move to the next selected error
    8. Produce final results

The actual LLM analysis is now integrated through:

    app.ai.graph.nodes.llm_analysis.run_llm_analysis

The workflow supports:

    RAG REUSE
        ↓
    Historical Solution

    OR

    RAG REVIEW / LLM_REQUIRED
        ↓
    Log-Type Specific LLM Analyzer
        ↓
    Structured AI Result
"""

from typing import Literal
from dataclasses import asdict
from app.ai.rag.custom_prompt_service import CustomPromptService
from app.ai.rag.custom_retrieval import contract_hash, evidence_hash, find_custom
from app.ai.rag.decision_engine import RAGDecisionResult
from uuid import uuid4

from langgraph.graph import END, START, StateGraph

from app.ai.graph.state import (
    AIAnalysisResult,
    AIAnalysisState,
    SelectedError,
)

from app.ai.graph.nodes.llm_analysis import (
    run_llm_analysis,
)

from app.config.ai_config import (
    is_rag_enabled,
)

from app.ai.rag.decision_engine import (
    RAGDecision,
    RAGDecisionEngine,
)

from app.ai.rag.embedding_service import (
    EmbeddingService,
)

from app.ai.rag.embedding_text import (
    build_embedding_text,
)

from app.ai.rag.retriever import (
    RAGRetriever,
)

from app.ai.graph.progress import (
    append_progress_event,
    report_progress,
)

from app.ai.progress.events import ProgressStatus

from app.ai.progress.tasks import ProgressTasks

from app.ai.rag.knowledge_store import KnowledgeStore

knowledge_store = KnowledgeStore()
# =============================================================================
# SERVICES
# =============================================================================

embedding_service = EmbeddingService()

rag_retriever = RAGRetriever()

rag_decision_engine = RAGDecisionEngine()


# =============================================================================
# NODE 1
# INITIALIZE
# =============================================================================


async def initialize_analysis(
    state: AIAnalysisState,
) -> dict:
    """
    Initialize the AI analysis workflow.
    """

    selected_errors = state.get(
        "selected_errors",
        [],
    )

    print("=" * 100)
    print("LANGGRAPH - INITIALIZE ANALYSIS")
    print("=" * 100)

    print(
        f"Selected Errors : "
        f"{len(selected_errors)}"
    )

    context = None
    if state.get("custom_prompt") and is_rag_enabled():
        if not state.get("owner_user_id"):
            raise ValueError("Custom RAG requires an owner")
        prepared = await CustomPromptService().prepare_custom_prompt(state["custom_prompt"])
        context = asdict(prepared) if prepared else None

    event = await report_progress(
        state,
        task_id=ProgressTasks.INITIALIZE,
        status=ProgressStatus.STARTED,
        progress=0,
        message="Starting AI analysis.",
    )

    return {
        "request_id": state.get(
            "request_id",
            str(uuid4()),
        ),

        "custom_context": context,
        "current_error_index": 0,

        "current_error": None,

        "final_results": [],

        "status": "processing",

        "current_task": (
            "Preparing selected errors"
        ),

        "progress": 0,

        "messages": [
            "AI analysis workflow started."
        ],

        "progress_event": event,

        "progress_events": [
            *state.get(
                "progress_events",
                [],
            ),
            event,
        ],

        "error": None,
    }


# =============================================================================
# NODE 2
# PREPARE CURRENT ERROR
# =============================================================================


async def prepare_current_error(
    state: AIAnalysisState,
) -> dict:
    """
    Load the current error from selected_errors.
    """

    selected_errors = state.get(
        "selected_errors",
        [],
    )

    current_index = state.get(
        "current_error_index",
        0,
    )

    print("=" * 100)
    print("LANGGRAPH - PREPARE CURRENT ERROR")
    print("=" * 100)

    print(
        f"Current Index : "
        f"{current_index}"
    )

    if current_index >= len(
        selected_errors
    ):

        return {
            "current_error": None,

            "current_task": (
                "No more errors to process"
            ),

            "progress": 100,
        }

    current_error = selected_errors[
        current_index
    ]

    print(
        f"Error ID      : "
        f"{current_error.get('error_id', '')}"
    )

    print(
        f"Log Type      : "
        f"{current_error.get('log_type', '')}"
    )

    print(
        f"File          : "
        f"{current_error.get('file_name', '')}"
    )

    event = await report_progress(
        {
            **state,
            "current_error": current_error,
        },
        task_id=ProgressTasks.PREPARE_ERROR,
        status=ProgressStatus.RUNNING,
        progress=10,
        message=(
            f"Preparing error "
            f"{current_error.get('error_id', '')}."
        ),
    )


    return {
        "current_error": current_error,

        "tier": current_error.get(
            "tier",
            "",
        ),

        "log_type": current_error.get(
            "log_type",
            "",
        ),

        "current_task": (
            "Evaluating error parameters"
        ),

        "progress": 10,

        "progress_event": event,

        "progress_events": [
            *state.get(
                "progress_events",
                [],
            ),
            event,
        ],

        "error": None,
    }


# =============================================================================
# NODE 3
# BUILD EMBEDDING TEXT
# =============================================================================


async def prepare_rag_query(
    state: AIAnalysisState,
) -> dict:
    """
    Build the semantic representation used for RAG.
    """

    current_error = state.get(
        "current_error"
    )

    if not current_error:

        return {
            "error": (
                "Current error is missing."
            ),

            "status": "error",
        }

    embedding_text = build_embedding_text(
        current_error
    )

    title = (
        current_error.get(
            "title",
            "",
        )
        or ""
    ).strip()

    log_type = (
        current_error.get(
            "log_type",
            "",
        )
        or ""
    ).strip().lower()

    error_signature = (
        f"{log_type}:{title.lower()}"
    )[:500]

    normalized_error = {
        "tier": current_error.get(
            "tier",
            "",
        ),

        "log_type": current_error.get(
            "log_type",
            "",
        ),

        "server": current_error.get(
            "server",
            "",
        ),

        "file_name": current_error.get(
            "file_name",
            "",
        ),

        "error_id": current_error.get(
            "error_id",
            "",
        ),

        "title": title,

        "severity": current_error.get(
            "severity",
            "",
        ),

        "timestamp": current_error.get(
            "timestamp",
            "",
        ),

        "error_signature": error_signature,
    }

    print("=" * 100)
    print("LANGGRAPH - PREPARE RAG QUERY")
    print("=" * 100)

    print(
        f"Error Signature : "
        f"{error_signature}"
    )

    print(
        f"Embedding Text Length : "
        f"{len(embedding_text)}"
    )

    event = await report_progress(
        state,
        task_id=ProgressTasks.PREPARE_RAG_QUERY,
        status=ProgressStatus.COMPLETED,
        progress=20,
        message="RAG query prepared.",
    )

    return {
        "normalized_error": normalized_error,

        "error_signature": error_signature,

        "embedding_text": embedding_text,

        "rag_query": embedding_text,

        "current_task": (
            "Preparing RAG search"
        ),

        "progress": 20,

        "progress_event": event,

        "progress_events": [
            *state.get(
                "progress_events",
                [],
            ),
            event,
        ],

        "error": None,
    }


# =============================================================================
# NODE 4
# GENERATE EMBEDDING
# =============================================================================


async def generate_rag_embedding(
    state: AIAnalysisState,
) -> dict:
    """
    Generate the vector representation of the current error.
    """

    embedding_text = state.get(
        "embedding_text",
        "",
    )

    if not embedding_text:

        return {
            "error": (
                "Embedding text is empty."
            ),

            "status": "error",
        }

    print("=" * 100)
    print("LANGGRAPH - GENERATE RAG EMBEDDING")
    print("=" * 100)

    embedding = await embedding_service.embed_text(
        embedding_text
    )

    event = await report_progress(
        state,
        task_id=ProgressTasks.GENERATE_EMBEDDING,
        status=ProgressStatus.COMPLETED,
        progress=30,
        message="Error embedding generated.",
    )

    print(
        f"Embedding Size : "
        f"{len(embedding)}"
    )

    normalized_error = dict(
        state.get(
            "normalized_error",
            {},
        )
    )

    normalized_error[
        "embedding"
    ] = embedding

    return {
        "normalized_error": normalized_error,

        "current_task": (
            "Searching historical knowledge"
        ),

        "progress": 30,

        "progress_event": event,

        "progress_events": [
            *state.get(
                "progress_events",
                [],
            ),
            event,
        ],

        "error": None,
    }


# =============================================================================
# NODE 5
# RAG RETRIEVAL
# =============================================================================


async def retrieve_rag_matches(
    state: AIAnalysisState,
) -> dict:
    """
    Search PostgreSQL + pgvector for similar errors.
    """

    normalized_error = state.get(
        "normalized_error",
        {},
    )

    embedding = normalized_error.get(
        "embedding"
    )

    if not embedding:

        return {
            "error": (
                "RAG embedding is missing."
            ),

            "status": "error",
        }

    tier = normalized_error.get(
        "tier"
    )

    log_type = normalized_error.get(
        "log_type"
    )

    print("=" * 100)
    print("LANGGRAPH - RAG RETRIEVAL")
    print("=" * 100)

    start_event = await report_progress(
        state,
        task_id=ProgressTasks.RETRIEVE_RAG,
        status=ProgressStatus.RUNNING,
        progress=35,
        message="Searching historical knowledge.",
    )

    matches = await rag_retriever.search(
        embedding=embedding,
        error_signature=state.get(
            "error_signature"
        ),
        tier=tier,
        log_type=log_type,
        limit=5,
        min_similarity=0.0,
    )

    complete_event = await report_progress(
        state,
        task_id=ProgressTasks.RETRIEVE_RAG,
        status=ProgressStatus.COMPLETED,
        progress=45,
        message=(
            f"Historical search completed. "
            f"{len(matches)} matches found."
        ),
    )

    print(
        f"RAG Matches : "
        f"{len(matches)}"
    )

    return {
        "rag_matches": matches,

        "current_task": (
            "Evaluating historical solutions"
        ),

        "progress": 45,

        "progress_event": complete_event,

        "progress_events": [
            *state.get(
                "progress_events",
                [],
            ),
            start_event,
            complete_event,
        ],

        "error": None,
    }


# =============================================================================
# NODE 6
# RAG DECISION
# =============================================================================


async def decide_rag(
    state: AIAnalysisState,
) -> dict:
    """
    Decide whether the historical knowledge can be reused.
    """

    matches = state.get(
        "rag_matches",
        [],
    )

    print("=" * 100)
    print("LANGGRAPH - RAG DECISION")
    print("=" * 100)

    # -------------------------------------------------------------------------
    # DEBUG - INSPECT RAG MATCHES BEFORE DECISION
    # -------------------------------------------------------------------------

    print(
        f"RAG Matches Count : {len(matches)}"
    )

    for index, match in enumerate(matches):

        print(
            f"RAG Match [{index}]"
        )

        print(
            f"  Knowledge ID      : "
            f"{match.get('knowledge_id')}"
        )

        print(
            f"  Similarity        : "
            f"{match.get('similarity')}"
        )

        print(
            f"  Verified          : "
            f"{match.get('verified')}"
        )

        print(
            f"  Resolution Status : "
            f"{match.get('resolution_status')}"
        )

        print(
            f"  Tier              : "
            f"{match.get('tier')}"
        )

        print(
            f"  Log Type          : "
            f"{match.get('log_type')}"
        )

    print("=" * 100)

    decision = rag_decision_engine.decide(matches)
    contract = None
    context = state.get("custom_context")
    if context:
        contract = contract_hash(state["current_error"]["log_type"])
        custom_match = await find_custom(rag_retriever, state, context, contract)
        if custom_match:
            decision = RAGDecisionResult(RAGDecision.REUSE, custom_match, custom_match["similarity"], "Compatible custom knowledge", "high")
        elif decision.decision == RAGDecision.REUSE:
            decision = RAGDecisionResult(RAGDecision.REVIEW, decision.match, decision.similarity, "Custom analysis required", decision.confidence)


    event = await report_progress(
        state,
        task_id=ProgressTasks.DECIDE_RAG,
        status=ProgressStatus.COMPLETED,
        progress=55,
        message=(
            f"RAG decision completed: "
            f"{decision.decision.value}"
            if hasattr(
                decision.decision,
                "value",
            )
            else (
                f"RAG decision completed: "
                f"{decision.decision}"
            )
        ),
    )

    rag_selected_match = (
        decision.match
    )

    return {
        "custom_contract_hash": contract,
        "rag_match_found": (
            decision.match is not None
        ),

        "rag_selected_match": (
            rag_selected_match
        ),

        "rag_similarity": (
            decision.similarity
        ),

        "rag_confidence": (
            decision.confidence
        ),

        "rag_reuse_solution": (
            decision.decision
            == RAGDecision.REUSE
        ),

        # ---------------------------------------------------------
        # RAG → LLM CONTEXT
        # ---------------------------------------------------------

        "rag_decision": (
            decision.decision.value
            if hasattr(
                decision.decision,
                "value",
            )
            else str(
                decision.decision
            )
        ),

        "rag_result": (
            dict(decision.match)
            if decision.match
            else None
        ),

        "current_task": (
            "RAG decision completed"
        ),

        "progress": 55,

        "progress_event": event,

        "progress_events": [
            *state.get(
                "progress_events",
                [],
            ),
            event,
        ],

        "error": None,
    }




def route_after_rag_or_skip(
    state: AIAnalysisState,
) -> str:
    """
    Route to the existing RAG flow when enabled.

    When RAG is disabled, skip embedding/retrieval/decision
    and go directly to the existing LLM analysis node.
    """

    if not is_rag_enabled():
        print("=" * 100)
        print("RAG DISABLED")
        print("Skipping embedding + retrieval + RAG decision.")
        print("Routing directly to LLM analysis.")
        print("=" * 100)

        return "llm_required"

    return "run_rag"
# =============================================================================
# ROUTER
# =============================================================================


def route_after_rag(
    state: AIAnalysisState,
) -> Literal[
    "reuse_rag",
    "llm_required",
]:
    """
    Route the workflow after RAG decision.

    High-confidence historical solution:
        → reuse_rag

    Medium/low/no-confidence:
        → llm_required
    """

    if state.get(
        "rag_reuse_solution",
        False,
    ):

        return "reuse_rag"

    return "llm_required"


# =============================================================================
# NODE 7
# REUSE RAG SOLUTION
# =============================================================================


async def reuse_rag_solution(
    state: AIAnalysisState,
) -> dict:
    """
    Build a final result using a trusted historical solution.

    This node does NOT call the LLM.
    """

    current_error = state.get(
        "current_error"
    )

    match = state.get(
        "rag_selected_match"
    )

    if not current_error:

        return {
            "error": (
                "Current error missing "
                "during RAG reuse."
            ),

            "status": "error",
        }

    if not match:

        return {
            "error": (
                "RAG reuse requested but "
                "no selected match exists."
            ),

            "status": "error",
        }

    event = await report_progress(
        state,
        task_id=ProgressTasks.REUSE_RAG,
        status=ProgressStatus.COMPLETED,
        progress=80,
        message="Historical solution reused.",
    )

    result: AIAnalysisResult = {

        "error_id": current_error.get(
            "error_id",
            "",
        ),

        "tier": current_error.get(
            "tier",
            "",
        ),

        "log_type": current_error.get(
            "log_type",
            "",
        ),

        "server": current_error.get(
            "server",
            "",
        ),

        "file_name": current_error.get(
            "file_name",
            "",
        ),

        "title": current_error.get(
            "title",
            "",
        ),

        "severity": current_error.get(
            "severity",
            "",
        ),

        "timestamp": current_error.get(
            "timestamp",
            "",
        ),

        "start_line": current_error.get(
            "start_line",
            0,
        ),

        "end_line": current_error.get(
            "end_line",
            0,
        ),

        "source": "rag",

        "rag_match": True,

        "rag_knowledge_id": match.get(
            "knowledge_id"
        ),

        "rag_similarity": match.get(
            "similarity"
        ),

        "confidence": state.get(
            "rag_confidence",
            "high",
        ),

        "root_cause": match.get(
            "root_cause",
            "",
        ),

        "root_cause_evidence": [],

        "solution": match.get(
            "solution",
            "",
        ),

        "optimization": match.get(
            "optimization",
            "",
        ),

        "source_code_analysis": "",

        "source_file": "",

        "source_line_number": None,

        "test_result": match.get(
            "test_result",
            {},
        ),

        "jira_description": match.get(
            "jira_description",
            "",
        ),

        "evidence": match.get(
            "evidence",
            [],
        ),

        "status": "completed",

        "error": None,
    }

    if match.get("custom_match"):
        result = {**match, **result, **{k: match[k] for k in ("error_summary", "root_cause_evidence", "source_code_analysis", "source_file", "source_line_number", "missing_information") if k in match}}

    final_results = list(
        state.get(
            "final_results",
            [],
        )
    )

    final_results.append(
        result
    )

    print("=" * 100)
    print("LANGGRAPH - RAG SOLUTION REUSED")
    print("=" * 100)

    print(
        f"Error ID     : "
        f"{result['error_id']}"
    )

    print(
        f"Knowledge ID : "
        f"{result['rag_knowledge_id']}"
    )

    print(
        f"Similarity   : "
        f"{result['rag_similarity']}"
    )

    return {
        "final_results": final_results,

        "current_task": (
            "Historical solution reused"
        ),

        "progress": 80,

        "progress_event": event,

        "progress_events": [
            *state.get(
                "progress_events",
                [],
            ),
            event,
        ],

        "error": None,
    }


# =============================================================================
# NODE 8
# LLM ANALYSIS
# =============================================================================


async def run_llm_analysis_node(
    state: AIAnalysisState,
) -> dict:
    """
    Adapter node for the actual LLM analysis implementation.

    The real implementation lives in:

        app.ai.graph.nodes.llm_analysis.run_llm_analysis

    This wrapper is intentionally kept small so the workflow
    owns the LangGraph node name while the LLM implementation
    remains in its dedicated node module.
    """

    print("=" * 100)
    print("LANGGRAPH - LLM ANALYSIS")
    print("=" * 100)

    start_event = await report_progress(
        state,
        task_id=ProgressTasks.PREPARE_LLM,
        status=ProgressStatus.RUNNING,
        progress=60,
        message="Starting AI analysis.",
    )

    result = await run_llm_analysis(
        state
    )

    complete_event = await report_progress(
        state,
        task_id=ProgressTasks.PREPARE_LLM,
        status=ProgressStatus.COMPLETED,
        progress=80,
        message="AI analysis completed.",
    )

    current_ai_result = result.get(
        "current_ai_result"
    )

    final_results = list(
        state.get(
            "final_results",
            [],
        )
    )

    if current_ai_result:

        final_results.append(
            current_ai_result
        )

    return {
        **result,

        "progress_event": complete_event,

        "progress_events": [
            *state.get(
                "progress_events",
                [],
            ),
            start_event,
            complete_event,
        ],
    }

# =============================================================================
# NODE — STORE LLM KNOWLEDGE
# =============================================================================


async def store_llm_knowledge(
    state: AIAnalysisState,
) -> dict:
    """
    Store a newly completed LLM analysis in the RAG knowledge base.

    IMPORTANT:
    - This node runs ONLY after LLM analysis.
    - RAG-reused results do not come here.
    - The embedding generated before RAG retrieval is reused.
    - No additional embedding API call is performed.
    """

    current_error = state.get(
        "current_error"
    )

    current_ai_result = state.get(
        "current_ai_result"
    )

    normalized_error = state.get(
        "normalized_error",
        {},
    )

    embedding_text = state.get(
        "embedding_text",
        "",
    )

    embedding = normalized_error.get(
        "embedding"
    )

    if not current_error:
        raise ValueError(
            "Cannot store LLM knowledge: "
            "current_error is missing."
        )

    if not current_ai_result:
        raise ValueError(
            "Cannot store LLM knowledge: "
            "current_ai_result is missing."
        )

    if not embedding:
        raise ValueError(
            "Cannot store LLM knowledge: "
            "RAG embedding is missing."
        )

    if not embedding_text:
        raise ValueError(
            "Cannot store LLM knowledge: "
            "embedding_text is empty."
        )

    print("=" * 100)
    print("LANGGRAPH - STORE LLM KNOWLEDGE")
    print("=" * 100)

    print(
        f"Error ID       : "
        f"{current_error.get('error_id', '')}"
    )

    print(
        f"Log Type       : "
        f"{current_error.get('log_type', '')}"
    )

    print(
        f"Error Signature: "
        f"{current_ai_result.get('error_signature', '')}"
    )

    print(
        f"Embedding Size : "
        f"{len(embedding)}"
    )

    custom_fields = None
    context = state.get("custom_context")
    if context:
        custom_fields = {**context, "default_prompt_hash": state["custom_contract_hash"], "owner_user_id": state["owner_user_id"], "parent_knowledge_id": (state.get("rag_selected_match") or {}).get("knowledge_id"), "metadata": {"embedding_provider": context["embedding_provider"], "embedding_model": context["embedding_model"], "evidence_hash": evidence_hash(current_error), "custom_result": current_ai_result}}
    knowledge_id = await knowledge_store.store_knowledge(
        error=current_error,
        embedding=embedding,
        embedding_text=embedding_text,
        analysis=current_ai_result,
        custom_fields=custom_fields,
    )

    print(
        f"Knowledge ID   : "
        f"{knowledge_id}"
    )

    print(
        "LLM analysis successfully stored in RAG."
    )

    print("=" * 100)

    return {
        "current_task": (
            "Historical knowledge stored"
        ),

        "progress": 85,

        "error": None,
    }

# =============================================================================
# NODE 9
# NEXT ERROR
# =============================================================================


async def move_to_next_error(
    state: AIAnalysisState,
) -> dict:
    """
    Move to the next selected error.
    """

    current_index = state.get(
        "current_error_index",
        0,
    )

    next_index = current_index + 1

    total_errors = len(
        state.get(
            "selected_errors",
            [],
        )
    )

    if total_errors > 0:

        progress = min(
            90,
            int(
                (
                    next_index
                    / total_errors
                )
                * 90
            ),
        )

    else:

        progress = 90

    event = await report_progress(
        state,
        task_id=ProgressTasks.PREPARE_ERROR,
        status=ProgressStatus.RUNNING,
        progress=progress,
        message=(
            f"Moving to error "
            f"{next_index + 1} of "
            f"{total_errors}."
        ),
    )

    print("=" * 100)
    print("LANGGRAPH - NEXT ERROR")
    print("=" * 100)

    print(
        f"Current Index : "
        f"{current_index}"
    )

    print(
        f"Next Index    : "
        f"{next_index}"
    )

    print(
        f"Total Errors  : "
        f"{total_errors}"
    )

    return {
        "current_error_index": next_index,

        "current_error": None,

        "normalized_error": {},

        "error_signature": "",

        "embedding_text": "",

        "rag_query": "",

        "rag_matches": [],

        "rag_match_found": False,

        "rag_selected_match": None,

        "rag_similarity": None,

        "rag_confidence": "",

        "rag_reuse_solution": False,
        "rag_decision": None,
        "rag_result": None,
        "current_ai_result": None,

        "current_task": (
            "Moving to next selected error"
        ),

        "progress": progress,

        "progress_event": event,

        "progress_events": [
            *state.get(
                "progress_events",
                [],
            ),
            event,
        ],

        "error": None,
    }


# =============================================================================
# FINALIZE
# =============================================================================


async def finalize_analysis(
    state: AIAnalysisState,
) -> dict:
    """
    Finalize the workflow.
    """

    final_results = state.get(
        "final_results",
        [],
    )
    event = await report_progress(
        state,
        task_id=ProgressTasks.FINALIZE,
        status=ProgressStatus.COMPLETED,
        progress=100,
        message="AI analysis workflow completed.",
    )

    print("=" * 100)
    print("LANGGRAPH - FINALIZE ANALYSIS")
    print("=" * 100)

    print(
        f"Final Results : "
        f"{len(final_results)}"
    )

    return {
        "status": "completed",

        "current_task": (
            "AI analysis workflow completed"
        ),

        "progress": 100,

        "progress_event": event,

        "progress_events": [
            *state.get(
                "progress_events",
                [],
            ),
            event,
        ],

        "messages": [
            *state.get(
                "messages",
                [],
            ),
            "AI analysis workflow completed.",
        ],

        "error": None,
    }


# =============================================================================
# ROUTER - MORE ERRORS?
# =============================================================================


def route_after_result(
    state: AIAnalysisState,
) -> Literal[
    "next_error",
    "finalize",
]:
    """
    Determine whether another selected error needs processing.
    """

    current_index = state.get(
        "current_error_index",
        0,
    )

    selected_errors = state.get(
        "selected_errors",
        [],
    )

    if (
        current_index + 1
        < len(selected_errors)
    ):

        return "next_error"

    return "finalize"




# =============================================================================
# BUILD GRAPH
# =============================================================================


def route_after_llm(
    state: AIAnalysisState,
) -> str:
    """
    After LLM analysis:

    RAG enabled:
        store the completed knowledge using the generated embedding.

    RAG disabled:
        skip knowledge storage because no embedding exists.
    """

    if not is_rag_enabled():
        print("=" * 100)
        print("RAG DISABLED")
        print("Skipping RAG knowledge storage.")
        print("Moving to next error.")
        print("=" * 100)

        return route_after_result(state)

    return "store_knowledge"


def build_ai_analysis_graph():

    graph = StateGraph(
        AIAnalysisState
    )

    # =========================================================================
    # NODES
    # =========================================================================

    graph.add_node(
        "initialize_analysis",
        initialize_analysis,
    )

    graph.add_node(
        "prepare_current_error",
        prepare_current_error,
    )

    graph.add_node(
        "prepare_rag_query",
        prepare_rag_query,
    )

    graph.add_node(
        "generate_rag_embedding",
        generate_rag_embedding,
    )

    graph.add_node(
        "retrieve_rag_matches",
        retrieve_rag_matches,
    )

    graph.add_node(
        "decide_rag",
        decide_rag,
    )

    graph.add_node(
        "reuse_rag_solution",
        reuse_rag_solution,
    )

    # =========================================================================
    # REAL LLM NODE
    #
    # IMPORTANT:
    #
    # LangGraph node name:
    #     "llm_analysis"
    #
    # Python implementation:
    #     run_llm_analysis_node
    #
    # The wrapper keeps the workflow clean and allows the actual
    # LLM implementation to remain in:
    #
    #     app/ai/graph/nodes/llm_analysis.py
    # =========================================================================

    graph.add_node(
        "llm_analysis",
        run_llm_analysis_node,
    )

    graph.add_node(
        "store_llm_knowledge",
        store_llm_knowledge,
    )

    graph.add_node(
        "move_to_next_error",
        move_to_next_error,
    )

    graph.add_node(
        "finalize_analysis",
        finalize_analysis,
    )

    # =========================================================================
    # START
    # =========================================================================

    graph.add_edge(
        START,
        "initialize_analysis",
    )

    # =========================================================================
    # MAIN PIPELINE
    # =========================================================================

    graph.add_edge(
        "initialize_analysis",
        "prepare_current_error",
    )

    graph.add_edge(
        "prepare_current_error",
        "prepare_rag_query",
    )

    # Original direct edge replaced by conditional RAG routing.
    # graph.add_edge(
    #     "prepare_rag_query",
    #     "generate_rag_embedding",
    # )

    graph.add_conditional_edges(
        "prepare_rag_query",
        route_after_rag_or_skip,
        {
            "run_rag": "generate_rag_embedding",
            "llm_required": "llm_analysis",
        },
    )

    graph.add_edge(
        "generate_rag_embedding",
        "retrieve_rag_matches",
    )

    graph.add_edge(
        "retrieve_rag_matches",
        "decide_rag",
    )

    # =========================================================================
    # RAG DECISION
    # =========================================================================

    graph.add_conditional_edges(
        "decide_rag",
        route_after_rag,
        {
            "reuse_rag": (
                "reuse_rag_solution"
            ),

            "llm_required": (
                "llm_analysis"
            ),
        },
    )

    # =========================================================================
    # RAG REUSE → NEXT ERROR / FINALIZE
    # =========================================================================

    graph.add_conditional_edges(
        "reuse_rag_solution",
        route_after_result,
        {
            "next_error": (
                "move_to_next_error"
            ),

            "finalize": (
                "finalize_analysis"
            ),
        },
    )

    # =========================================================================
    # LLM ANALYSIS → NEXT ERROR / FINALIZE
    # =========================================================================

  #  graph.add_edge(
   #         "llm_analysis",
    #        "store_llm_knowledge",
     #   )
    
    graph.add_conditional_edges(
        "llm_analysis",
        route_after_llm,
        {
            "store_knowledge": "store_llm_knowledge",
            "next_error": "move_to_next_error",
            "finalize": "finalize_analysis",
        },
    )

    graph.add_conditional_edges(
        "store_llm_knowledge",
        route_after_result,
        {
            "next_error": (
                "move_to_next_error"
            ),

            "finalize": (
                "finalize_analysis"
            ),
        },
    )

    # =========================================================================
    # LOOP
    # =========================================================================

    graph.add_edge(
        "move_to_next_error",
        "prepare_current_error",
    )

    # =========================================================================
    # END
    # =========================================================================

    graph.add_edge(
        "finalize_analysis",
        END,
    )

    return graph.compile()


# =============================================================================
# COMPILED GRAPH
# =============================================================================


ai_analysis_graph = build_ai_analysis_graph()
