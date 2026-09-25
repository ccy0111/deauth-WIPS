import unittest

from tools.data_generator.split_awid3_deauth import assign_roles, build_outputs


class Awid3SplitTest(unittest.TestCase):
    def setUp(self):
        self.rows = []
        deauth = [0, 0, 0, 10, 20, 15, 15, 10, 20]
        for index, positive in enumerate(deauth):
            self.rows.append({
                "source_id": f"source-{index}",
                "source_file": f"Deauth_{index}.csv",
                "source_number": index,
                "row_count": 100,
                "normal_count": 100 - positive,
                "deauth_count": positive,
            })

    def test_split_is_deterministic_and_keeps_sources_intact(self):
        first = assign_roles(self.rows, seed=7)
        second = assign_roles(self.rows, seed=7)
        self.assertEqual(first, second)
        self.assertEqual(set(first), {row["source_id"] for row in self.rows})
        self.assertEqual({role for role, _ in first.values()}, {"development", "validation", "test"})

    def test_adjacent_positive_pairs_stay_together(self):
        assignment = assign_roles(self.rows, seed=7)
        for left, right in ((3, 4), (5, 6), (7, 8)):
            self.assertEqual(assignment[f"source-{left}"], assignment[f"source-{right}"])

    def test_summary_counts_every_row_once(self):
        assignment = assign_roles(self.rows, seed=7)
        output, summary = build_outputs(self.rows, assignment, seed=7)
        self.assertEqual(sum(item["row_count"] for item in output), 900)
        self.assertEqual(sum(item["row_count"] for item in summary["summary"]), 900)
        self.assertEqual(sum(item["deauth_count"] for item in summary["summary"]), 90)


if __name__ == "__main__":
    unittest.main()
