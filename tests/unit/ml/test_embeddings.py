from pathlib import Path

import numpy as np
import pytest

MODEL_DIR = Path(__file__).parents[3] / ".models"


@pytest.mark.slow
def test_real_model_puts_a_backend_job_closer_to_the_backend_resume():
    from jobagents.ml.embeddings import FastEmbedder

    vectors = FastEmbedder(str(MODEL_DIR)).embed(
        [
            "Senior Python Backend Engineer, FastAPI, AWS",
            "Python backend developer: FastAPI services, PostgreSQL, AWS Lambda",
            "Android Kotlin mobile developer",
        ]
    )
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0)
    job, backend, android = vectors
    assert float(job @ backend) > float(job @ android)
