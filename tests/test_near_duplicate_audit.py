from scripts.audit_near_duplicates import (
    band_keys,
    hamming_distance,
    jaccard_similarity,
    simhash,
    token_shingles,
    verify_near_duplicate,
)


def test_token_shingles_and_simhash_are_deterministic():
    tokens = list(range(80))
    first = token_shingles(tokens)
    second = token_shingles(tokens)
    assert first == second
    assert simhash(first) == simhash(second)
    assert len(band_keys(simhash(first))) == 8


def test_exact_sequences_are_verified_near_duplicates():
    shingles = token_shingles(list(range(80)))
    accepted, similarity, distance, ratio = verify_near_duplicate(shingles, shingles, 80, 80)
    assert accepted is True
    assert similarity == 1.0
    assert distance == 0
    assert ratio == 1.0


def test_small_edit_has_high_shingle_similarity():
    base = list(range(100))
    edited = base.copy()
    edited[50] = 10_000
    base_shingles = token_shingles(base)
    edited_shingles = token_shingles(edited)
    similarity = jaccard_similarity(base_shingles, edited_shingles)
    assert similarity > 0.85
    assert hamming_distance(simhash(base_shingles), simhash(edited_shingles)) < 20


def test_dissimilar_sequences_do_not_pass_near_duplicate_threshold():
    left = token_shingles(list(range(80)))
    right = token_shingles(list(range(1000, 1080)))
    accepted, similarity, _, _ = verify_near_duplicate(left, right, 80, 80)
    assert accepted is False
    assert similarity < 0.85
