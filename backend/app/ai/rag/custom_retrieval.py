"""Custom RAG retrieval isolated from default knowledge."""
import hashlib
import inspect
import json
from pgvector.psycopg import Vector
from app.ai.llm.analyzers import AnalyzerFactory
from app.ai.llm.prompt_builder import PromptBuilder
from app.ai.rag.custom_prompt_service import CustomPromptService


def contract_hash(log_type):
    analyzer = AnalyzerFactory.get_analyzer(log_type=log_type, llm_service=None)
    return CustomPromptService.generate_default_prompt_hash(
        log_type=log_type, system_prompt=analyzer.get_system_prompt(),
        user_prompt_template=inspect.getsource(type(analyzer).analyze) + inspect.getsource(PromptBuilder),
        response_schema={"analyzer_module": inspect.getsource(inspect.getmodule(type(analyzer))), "schemas": {name: obj.model_json_schema() for name, obj in vars(inspect.getmodule(type(analyzer))).items() if isinstance(obj, type) and hasattr(obj, "model_json_schema")}},
    )


def evidence_hash(error):
    payload = {k: error.get(k) for k in ("tier", "log_type", "server", "file_path", "title", "error_content", "lines")}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


async def find_custom(retriever, state, context, contract):
    error = state["current_error"]
    params = {"e": Vector(state["normalized_error"]["embedding"]), "p": Vector(context["custom_prompt_embedding"]),
              "owner": state["owner_user_id"], "tier": error["tier"], "log": error["log_type"],
              "contract": contract, "provider": context["embedding_provider"], "model": context["embedding_model"],
              "hash": context["custom_prompt_hash"], "evidence": evidence_hash(error)}
    conn = await retriever._connect()
    try:
        async with conn.cursor() as cur:
            await cur.execute("""SELECT id, 1-(embedding <=> %(e)s), 1-(custom_prompt_embedding <=> %(p)s), metadata
                FROM ai_knowledge_items WHERE prompt_type='custom' AND owner_user_id=%(owner)s
                AND tier=%(tier)s AND log_type=%(log)s AND default_prompt_hash=%(contract)s
                AND metadata->>'embedding_provider'=%(provider)s AND metadata->>'embedding_model'=%(model)s
                AND metadata->>'evidence_hash'=%(evidence)s AND metadata ? 'custom_result'
                AND ((verified AND resolution_status IN ('verified','resolved')
                      AND 1-(embedding <=> %(e)s)>=0.92 AND 1-(custom_prompt_embedding <=> %(p)s)>=0.92)
                  OR (NOT verified AND resolution_status='completed' AND custom_prompt_hash=%(hash)s
                      AND 1-(embedding <=> %(e)s)>=0.97 AND 1-(custom_prompt_embedding <=> %(p)s)>=0.97))
                ORDER BY verified DESC, (embedding <=> %(e)s)+(custom_prompt_embedding <=> %(p)s), id DESC LIMIT 1""", params)
            row = await cur.fetchone()
            if row:
                return {**row[3]["custom_result"], "knowledge_id": row[0], "similarity": float(row[1]), "prompt_similarity": float(row[2]), "custom_match": True}
    finally:
        await conn.close()
    return None
