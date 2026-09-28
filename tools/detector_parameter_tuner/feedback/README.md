# Feedback

Detector 튜닝의 `EvaluationResult`를 JSON으로 저장하고 다음 Stage로 넘길 후보를 선택한다.

## 공개 API

```python
select_top(results, count)
save_candidate(output_dir, stage_name, candidate_number, result)
save_selected(output_dir, stage_name, results)
save_final_test(output_dir, result)
```

`select_top`은 F1 내림차순, Recall 내림차순으로 정렬한다. 지표가 `None`인 후보는 해당 지표에서 가장 뒤에 두며, 두 지표가 같으면 입력 순서를 유지한다. Orchestration은 후보 번호 순서로 결과를 전달해야 한다.

저장 함수는 필요한 디렉터리를 자동으로 만들고 다음 구조의 UTF-8 JSON을 생성한다.

```text
tuning-result/
├── stage-01-window-and-burst/
│   ├── candidates/candidate-0001.json
│   └── selected.json
├── stage-02-thresholds/
│   └── ...
├── stage-03-attack-count/
│   └── ...
└── final-test.json
```

- 후보 파일과 `final-test.json`에는 `EvaluationResult` 객체 하나를 저장한다.
- `selected.json`에는 통과한 `EvaluationResult`를 순위 순서의 JSON 배열로 저장한다.
- 파일명은 후보 번호만 사용하며 파라미터 해시나 별도 ID를 만들지 않는다.
