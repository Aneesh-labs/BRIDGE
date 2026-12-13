"""Confirmed defect regression fixtures for BRIDGE Assessment Intelligence Engine 1.0."""

from __future__ import annotations

# Case A (Q3 / Q18): Two questions testing the exact same concept/formula with near-identical scenario.
CASE_A_DUPLICATE_CONCEPT_PAIR: tuple[dict, dict] = (
    {
        "q_id": "Q1_03",
        "a_id": "A1_03",
        "prompt": "A solution is prepared by dissolving 15 g of NaCl in 135 g of water. What is the mass by mass percentage of NaCl in the solution?",
        "options": ["10%", "11.1%", "15%", "88.9%"],
        "correct_answer": "10%",
        "concept": "Mass by Mass Percentage",
        "explanation": "Total mass = 15 + 135 = 150 g. Mass % = (15 / 150) * 100 = 10%.",
        "source_ref": "Ch 5 Mixtures.pdf - Section 5.2",
    },
    {
        "q_id": "Q2_18",
        "a_id": "A2_18",
        "prompt": "If 20 g of sugar is dissolved in 180 g of water, calculate the mass by mass percentage of sugar in the resulting solution.",
        "options": ["10%", "11.1%", "20%", "90%"],
        "correct_answer": "10%",
        "concept": "Mass by Mass Percentage",
        "explanation": "Total mass = 20 + 180 = 200 g. Mass % = (20 / 200) * 100 = 10%.",
        "source_ref": "Ch 5 Mixtures.pdf - Section 5.2",
    },
)

# Case B (Q13 / Q14): Near-duplicate wording / paraphrase of the same question.
CASE_B_NEAR_DUPLICATE_PAIR: tuple[dict, dict] = (
    {
        "q_id": "Q1_13",
        "a_id": "A1_13",
        "prompt": "Which separation technique is most appropriate for separating two miscible liquids whose boiling points differ by less than 25 K?",
        "options": [
            "Fractional distillation",
            "Simple distillation",
            "Separating funnel",
            "Sublimation",
        ],
        "correct_answer": "Fractional distillation",
        "concept": "Fractional Distillation",
        "explanation": "Miscible liquids with a boiling point difference under 25 K require a fractionating column.",
        "source_ref": "Ch 5 Mixtures.pdf - Section 5.4",
    },
    {
        "q_id": "Q1_14",
        "a_id": "A1_14",
        "prompt": "What separation method should be used to separate two miscible liquids having a boiling point difference of less than 25 K?",
        "options": [
            "Fractional distillation",
            "Simple distillation",
            "Centrifugation",
            "Chromatography",
        ],
        "correct_answer": "Fractional distillation",
        "concept": "Fractional Distillation",
        "explanation": "Fractional distillation separates miscible liquids when boiling points differ by less than 25 K.",
        "source_ref": "Ch 5 Mixtures.pdf - Section 5.4",
    },
)

# Case C: Mathematical defect (perfect square n vs sqrt(n) confusion) + option mismatch.
CASE_C_PERFECT_SQUARE_DEFECT: dict = {
    "q_id": "Q1_07",
    "a_id": "A1_07",
    "prompt": "For a positive integer n, if sqrt(n) is rational, what is the value of sqrt(16)?",
    "options": ["16", "8", "2", "1"],
    "correct_answer": "4",  # Missing from options! Also tests sqrt(16)=4 vs n=16 confusion.
    "concept": "Perfect Squares and Square Roots",
    "explanation": "Since 16 is a perfect square, sqrt(16) = 16.",  # Mathematically wrong explanation!
    "source_ref": "Ch 1 Number Systems.pdf",
}

CASE_C_VALID_MATH_QUESTION: dict = {
    "q_id": "Q1_08",
    "a_id": "A1_08",
    "prompt": "If n = 144 is a perfect square, what is the positive value of sqrt(n) + 3?",
    "options": ["15", "12", "147", "9"],
    "correct_answer": "15",
    "concept": "Perfect Squares and Square Roots",
    "explanation": "sqrt(144) = 12, so sqrt(n) + 3 = 12 + 3 = 15.",
    "source_ref": "Ch 1 Number Systems.pdf",
}
