"""Answer quality, judged by DeepEval. Expected answers come from the two documents in uploaded_schemes."""
import os

import pytest
from deepeval import assert_test
from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric, GEval
from deepeval.test_case import LLMTestCase, SingleTurnParams

import backend

JUDGE = os.getenv("EVAL_MODEL", "gpt-4.1-mini")

CASES = [
    ("How much money does PM-KISAN give each year?", [], "English",
     "₹6,000 per year per eligible farmer family."),
    ("What premium do farmers pay for crop insurance under PMFBY?", [], "English",
     "2% of the sum insured for Kharif crops, 1.5% for Rabi crops and 5% for commercial/horticultural crops."),
    ("What pension does PM-KMY give and who can join?", [], "English",
     "₹3,000 per month after age 60, for farmers aged 18 to 40 with landholding up to 2 hectares."),
    ("What is the generator subsidy in Tamil Nadu?", [], "English",
     "25% of the cost of the generator set, up to 125 KVA capacity."),
    ("Who is excluded from it?",
     [("What is PM-KISAN?", "PM-KISAN gives eligible farmer families ₹6,000 per year.")], "English",
     "Institutional landholders, holders of constitutional posts, government employees except Group D, "
     "income tax payers, professionals, and pensioners with pensions above ₹10,000 per month."),
    ("PM-KISAN திட்டத்தில் ஆண்டுக்கு எவ்வளவு பணம் கிடைக்கும்?", [], "Tamil",
     "₹6,000 per year. The answer must be in Tamil."),
]


@pytest.fixture(scope="session")
def vectorstore():
    store = backend.get_vectorstore()
    assert store is not None, "No index found: upload the scheme PDFs first"
    return store


@pytest.mark.parametrize("question,history,language,expected", CASES, ids=[c[0][:30] for c in CASES])
def test_answer(vectorstore, question, history, language, expected):
    result = backend.answer_question(vectorstore, question, history, language)
    assert result["blocked"] is None, result["answer"]
    asked = f"(Earlier question: {history[-1][0]}) {question}" if history else question
    assert_test(
        LLMTestCase(
            input=asked,
            actual_output=result["answer"],
            expected_output=expected,
            retrieval_context=result["contexts"],
        ),
        [
            FaithfulnessMetric(threshold=0.8, model=JUDGE),
            AnswerRelevancyMetric(threshold=0.7, model=JUDGE),
            GEval(
                name="Correctness",
                criteria="The actual output must contain the key facts of the expected output and must not "
                         "contradict them. Extra detail and different wording or language are fine.",
                evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT,
                                   SingleTurnParams.EXPECTED_OUTPUT],
                threshold=0.7,
                model=JUDGE,
            ),
        ],
    )


def test_says_so_when_not_in_documents(vectorstore):
    result = backend.answer_question(
        vectorstore, "What is the phone number of the agriculture office in Madurai?", [], "English")
    assert_test(
        LLMTestCase(input="Phone number of the agriculture office in Madurai?", actual_output=result["answer"]),
        [GEval(
            name="Admits missing information",
            criteria="The output must say the information is not known or not found, and must not give a phone number.",
            evaluation_params=[SingleTurnParams.ACTUAL_OUTPUT], threshold=0.7, model=JUDGE)],
    )
