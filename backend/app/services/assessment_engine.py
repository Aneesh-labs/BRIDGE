"""AssessmentEngineService: end-to-end orchestrator for BRIDGE Assessment Intelligence Engine 1.0."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.assessment import ENGINE_VERSION
from app.assessment.domain.models import CandidateQuestion, QualityScoreBreakdown
from app.assessment.evaluation import QualityExaminer
from app.assessment.generation import BatchCaller, CandidateGenerator
from app.assessment.originality import OriginalityEngine
from app.assessment.planning import build_assessment_blueprint
from app.assessment.selection import BoundedRepairService, select_diverse_final_bank
from app.assessment.source import build_exercise_inventory
from app.assessment.verification import AnswerVerifier
from app.ingestion.doc_intelligence import HierarchicalDocument


@dataclass(frozen=True)
class AssessmentBankBuildResult:
    questions: list[dict[str, Any]]
    question_count: int
    target_count: int
    engine_version: str
    subject_domain: str
    difficulty_distribution: dict[str, int] = field(default_factory=dict)
    bloom_distribution: dict[str, int] = field(default_factory=dict)
    excluded_exercise_count: int = 0
    candidate_pool_count: int = 0
    rejected_count: int = 0
    repaired_count: int = 0
    insufficient_valid_count: bool = False
    shortfall_reason: str = ""
    average_quality_score: float = 0.0


class AssessmentEngineService:
    """Runs the multi-stage assessment pipeline: classify -> plan -> generate -> dedup -> verify -> evaluate -> select."""

    def __init__(self, call_operation: BatchCaller) -> None:
        self._call_operation = call_operation
        self._verifier = AnswerVerifier()
        self._examiner = QualityExaminer()
        self._repairer = BoundedRepairService(max_attempts=2)

    async def build_question_bank(
        self,
        *,
        hdoc: HierarchicalDocument,
        knowledge_content: dict[str, Any] | None = None,
        target_count: int = 50,
        overgeneration_factor: float = 1.4,
        batch_size: int = 6,
        profile: str = "standard",
        concurrency: int = 2,
        existing_prompts: list[str] | None = None,
    ) -> AssessmentBankBuildResult:
        # 1. Source classification & exercise exclusion inventory
        inventory = build_exercise_inventory(hdoc)
        filtered_ctx = inventory.to_filtered_context_dict(hdoc)

        # 2. Assessment Blueprint
        blueprint = build_assessment_blueprint(
            inventory=inventory,
            knowledge_content=knowledge_content,
            target_final_count=target_count,
            overgeneration_factor=overgeneration_factor,
            batch_size=batch_size,
        )

        # 3. Cost-aware small-batch candidate generation
        generator = CandidateGenerator(self._call_operation)
        pool = await generator.generate_pool(
            blueprint=blueprint,
            inventory=inventory,
            filtered_context=filtered_ctx,
            profile=profile,
            concurrency=concurrency,
        )

        # 4. Global Originality + Verification + Independent Quality Evaluation + Bounded Repair
        originality = OriginalityEngine()
        originality.register_excluded_exercises(inventory.excluded_prompt_texts())
        for idx, prev_prompt in enumerate(existing_prompts or [], start=1):
            originality.register_accepted(f"existing_{idx}", prev_prompt)

        scored: list[tuple[CandidateQuestion, QualityScoreBreakdown]] = []
        rejected_count = 0
        repaired_count = 0

        for cand in pool:
            orig_res = originality.check_candidate(cand)
            if not orig_res.is_original:
                rejected_count += 1
                continue

            ver_res = self._verifier.verify(cand)
            qual = self._examiner.evaluate(
                cand,
                originality_result=orig_res,
                verification_result=ver_res,
            )

            if qual.decision == "REPAIR":
                repaired_cand, attempts = await self._repairer.repair(
                    cand,
                    quality=qual,
                    verification=ver_res,
                )
                if attempts > 0:
                    repaired_count += 1
                    ver_res = self._verifier.verify(repaired_cand)
                    qual = self._examiner.evaluate(
                        repaired_cand,
                        originality_result=orig_res,
                        verification_result=ver_res,
                    )
                    cand = repaired_cand

            if qual.decision == "ACCEPT" and ver_res.passed:
                originality.register_accepted(
                    cand.candidate_id,
                    cand.prompt,
                    cand.concept,
                    cand.correct_answer,
                )
                scored.append((cand, qual))
            else:
                rejected_count += 1

        # 5. Diversity-aware final selection & stable ID assignment
        selection = select_diverse_final_bank(
            scored_candidates=scored,
            blueprint=blueprint,
            source_id=hdoc.source_id,
            filename=hdoc.filename,
            target_count=target_count,
        )

        avg_q = (
            round(sum(q.quality_score for q in selection.questions) / len(selection.questions), 2)
            if selection.questions
            else 0.0
        )

        return AssessmentBankBuildResult(
            questions=[q.to_bank_dict() for q in selection.questions],
            question_count=len(selection.questions),
            target_count=target_count,
            engine_version=ENGINE_VERSION,
            subject_domain=blueprint.subject_domain.value,
            difficulty_distribution=selection.difficulty_distribution,
            bloom_distribution=selection.bloom_distribution,
            excluded_exercise_count=len(inventory.excluded_questions),
            candidate_pool_count=len(pool),
            rejected_count=rejected_count,
            repaired_count=repaired_count,
            insufficient_valid_count=selection.insufficient_valid_count,
            shortfall_reason=selection.shortfall_reason,
            average_quality_score=avg_q,
        )
