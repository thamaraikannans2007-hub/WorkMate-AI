import re


def _split_long_sentence(sentence: str, chunk_size: int) -> list[str]:
    if len(sentence) <= chunk_size:
        return [sentence]

    pieces: list[str] = []
    current = ""
    for word in sentence.split():
        if len(word) > chunk_size:
            if current:
                pieces.append(current)
                current = ""
            pieces.extend(
                word[index : index + chunk_size]
                for index in range(0, len(word), chunk_size)
            )
            continue

        candidate = f"{current} {word}" if current else word
        if len(candidate) > chunk_size:
            pieces.append(current)
            current = word
        else:
            current = candidate

    if current:
        pieces.append(current)
    return pieces


def _overlap_tail(text: str, max_chars: int) -> str:
    if max_chars <= 0:
        return ""
    if len(text) <= max_chars:
        return text

    tail = text[-max_chars:]
    first_space = tail.find(" ")
    return tail[first_space + 1 :] if first_space >= 0 else tail


def chunk_text(
    text: str,
    chunk_size: int = 2000,
    overlap: int = 400,
) -> list[str]:
    if not isinstance(text, str):
        raise TypeError("Text to chunk must be a string.")
    if chunk_size < 1:
        raise ValueError("Chunk size must be greater than zero.")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("Overlap must be at least zero and smaller than chunk size.")

    normalized_text = re.sub(r"\s+", " ", text).strip()
    if not normalized_text:
        return []

    sentences = re.split(r"(?<=[.!?])\s+", normalized_text)
    sentence_pieces = [
        piece
        for sentence in sentences
        for piece in _split_long_sentence(sentence, chunk_size)
    ]

    chunks: list[str] = []
    current = ""
    for sentence in sentence_pieces:
        candidate = f"{current} {sentence}" if current else sentence
        if len(candidate) <= chunk_size:
            current = candidate
            continue

        if current:
            chunks.append(current)
        available_overlap = min(overlap, chunk_size - len(sentence) - 1)
        tail = _overlap_tail(current, available_overlap)
        current = f"{tail} {sentence}" if tail else sentence

    if current:
        chunks.append(current)
    return chunks
