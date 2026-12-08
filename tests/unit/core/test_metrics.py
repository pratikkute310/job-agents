import json

from jobagents.core import metrics


def test_emit_prints_one_cloudwatch_emf_line(capsys, monkeypatch):
    monkeypatch.setenv("JA_ENV", "prod")
    metrics.emit("PipelineDelaySeconds", 12.5)
    line = json.loads(capsys.readouterr().out)
    assert line["PipelineDelaySeconds"] == 12.5
    assert line["env"] == "prod"
    assert line["_aws"]["CloudWatchMetrics"] == [
        {
            "Namespace": "JobAgents",
            "Dimensions": [["env"]],
            "Metrics": [{"Name": "PipelineDelaySeconds", "Unit": "Seconds"}],
        }
    ]
    assert isinstance(line["_aws"]["Timestamp"], int)


def test_emit_with_another_unit(capsys):
    metrics.emit("AlertsSent", 1, unit="Count")
    line = json.loads(capsys.readouterr().out)
    assert line["_aws"]["CloudWatchMetrics"][0]["Metrics"] == [
        {"Name": "AlertsSent", "Unit": "Count"}
    ]
