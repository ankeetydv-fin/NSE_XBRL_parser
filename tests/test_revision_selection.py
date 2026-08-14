import pytest
from datetime import datetime
from zoneinfo import ZoneInfo

from nse.revision import select_latest_submission
from nse.errors import FilingSelectionAmbiguityError, InvalidFilingMetadataError


IST = ZoneInfo("Asia/Kolkata")


def make_record(seq_id: str, sub_type: str, revised: str | None = None,
                broadcast: str | None = None, creation: str | None = None) -> dict:
    return {
        "seq_Id": seq_id,
        "type_Sub": sub_type,
        "revised_Date": revised,
        "broadcast_Date": broadcast,
        "creation_Date": creation,
        "symbol": "TEST",
        "qe_Date": "31-MAR-2026",
        "audited": "Audited",
        "consolidated": "Standalone",
    }


class TestSelectLatestSubmission:
    def test_single_original_no_revisions(self):
        rec = make_record("123", "Original", broadcast="09-Apr-2026 23:42:16")
        result = select_latest_submission([rec])
        assert result["selected_submission"]["seq_Id"] == "123"
        assert len(result["candidate_submissions"]) == 1

    def test_multiple_originals_no_revisions_raises(self):
        rec1 = make_record("123", "Original", broadcast="09-Apr-2026 23:42:16")
        rec2 = make_record("456", "Original", broadcast="09-Apr-2026 23:42:16")
        with pytest.raises(FilingSelectionAmbiguityError):
            select_latest_submission([rec1, rec2])

    def test_revision_selected_over_original(self):
        orig = make_record("111", "Original", broadcast="05-May-2026 21:48:59")
        rev = make_record("222", "Revision", revised="07-May-2026 18:28:47")
        result = select_latest_submission([orig, rev])
        assert result["selected_submission"]["seq_Id"] == "222"

    def test_latest_revision_by_revised_date(self):
        rev1 = make_record("111", "Revision", revised="06-May-2026 19:29:57")
        rev2 = make_record("222", "Revision", revised="07-May-2026 18:28:47")
        orig = make_record("333", "Original", broadcast="05-May-2026 21:48:59")
        # Order doesn't matter
        result = select_latest_submission([rev1, orig, rev2])
        assert result["selected_submission"]["seq_Id"] == "222"

    def test_shuffled_order_still_picks_latest(self):
        rev1 = make_record("111", "Revision", revised="06-May-2026 19:29:57")
        rev2 = make_record("222", "Revision", revised="07-May-2026 18:28:47")
        orig = make_record("333", "Original", broadcast="05-May-2026 21:48:59")
        result = select_latest_submission([rev2, orig, rev1])
        assert result["selected_submission"]["seq_Id"] == "222"

    def test_test_a_revision_beats_original_regardless_of_order(self):
        # Mandated Test A: [revision_2, original, revision_1] -> revision_2
        original = make_record("100", "Original", broadcast="01-May-2026 10:00:00")
        revision_1 = make_record("200", "Revision", revised="02-May-2026 10:00:00")
        revision_2 = make_record("300", "Revision", revised="03-May-2026 10:00:00")
        result = select_latest_submission([revision_2, original, revision_1])
        assert result["selected_submission"]["seq_Id"] == "300"
        assert result["selected_submission"]["type_Sub"] == "Revision"

    def test_tie_on_revised_date_raises(self):
        rev1 = make_record("111", "Revision", revised="07-May-2026 18:28:47")
        rev2 = make_record("222", "Revision", revised="07-May-2026 18:28:47")
        with pytest.raises(FilingSelectionAmbiguityError) as exc:
            select_latest_submission([rev1, rev2])
        assert "identical timestamp" in str(exc.value)

    def test_fallback_to_broadcast_date_when_revised_none(self):
        rev1 = make_record("111", "Revision", revised=None, broadcast="06-May-2026 19:29:57")
        rev2 = make_record("222", "Revision", revised=None, broadcast="07-May-2026 18:28:47")
        result = select_latest_submission([rev1, rev2])
        assert result["selected_submission"]["seq_Id"] == "222"

    def test_fallback_to_creation_date_when_both_none(self):
        rev1 = make_record("111", "Revision", revised=None, broadcast=None, creation="06-May-2026 19:29:58")
        rev2 = make_record("222", "Revision", revised=None, broadcast=None, creation="07-May-2026 18:28:47")
        result = select_latest_submission([rev1, rev2])
        assert result["selected_submission"]["seq_Id"] == "222"

    def test_all_timestamps_none_raises(self):
        rev1 = make_record("111", "Revision", revised=None, broadcast=None, creation=None)
        rev2 = make_record("222", "Revision", revised=None, broadcast=None, creation=None)
        with pytest.raises(FilingSelectionAmbiguityError) as exc:
            select_latest_submission([rev1, rev2])
        assert "no usable timestamp" in str(exc.value)

    def test_unknown_type_sub_raises(self):
        rec = make_record("123", "Correction")
        with pytest.raises(InvalidFilingMetadataError) as exc:
            select_latest_submission([rec])
        assert "Unknown submission type" in str(exc.value)

    def test_candidate_submissions_preserved(self):
        orig = make_record("111", "Original", broadcast="05-May-2026 21:48:59")
        rev1 = make_record("222", "Revision", revised="06-May-2026 19:29:57")
        rev2 = make_record("333", "Revision", revised="07-May-2026 18:28:47")
        result = select_latest_submission([orig, rev1, rev2])
        assert len(result["candidate_submissions"]) == 3
        assert result["selected_submission"]["seq_Id"] == "333"