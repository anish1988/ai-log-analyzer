"""Read-only prompt preview; never sends a request to an LLM."""
import ast
import inspect
import textwrap

from app.ai.llm.analyzers.telephony import TelephonyLogAnalyzer
from app.ai.llm.prompt_builder import PromptBuilder


def _render_template(node: ast.JoinedStr) -> str:
    parts = []
    for value in node.values:
        if isinstance(value, ast.Constant):
            parts.append(str(value.value))
        elif isinstance(value, ast.FormattedValue):
            parts.append("[Runtime: " + ast.unparse(value.value) + "]")
    return "".join(parts).strip()


def build_default_user_preview(analyzer, log_type: str) -> str:
    if isinstance(analyzer, TelephonyLogAnalyzer):
        tree = ast.parse(textwrap.dedent(inspect.getsource(type(analyzer).analyze)))
        templates = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.JoinedStr):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id in {"user_prompt", "historical_section"}:
                        templates[target.id] = _render_template(node.value)
        return templates["user_prompt"].replace(
            "[Runtime: historical_section]",
            "[If historical knowledge is available:]\n" + templates["historical_section"]
            + "\n[Otherwise: No historical RAG knowledge was found.]",
        )
    fields = ("error_id", "title", "severity", "timestamp", "tier", "server", "file_name", "file_path", "start_line", "end_line", "total_lines", "error_content")
    error = {field: "[Runtime: " + field + "]" for field in fields}
    error["lines"] = [{"line_number": "[Runtime: line number]", "raw": "[Runtime: log line]"}]
    return PromptBuilder.build_user_prompt(error=error, log_type=log_type,
        historical_context={"preview": "[Runtime: eligible historical RAG context, or null]"})
