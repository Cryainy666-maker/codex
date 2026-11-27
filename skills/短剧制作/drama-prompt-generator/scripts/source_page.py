"""Bound existing original paragraphs; never certify extraction or actual reading."""
import json


def page_text(page):
    return json.dumps(page, ensure_ascii=False, separators=(',', ':')) + '\n'


def source_page(paragraphs, source_ref, position=(0, 0), *, max_bytes):
    """Offsets are Unicode characters; paragraph indices/positions are zero-based."""
    if (not isinstance(paragraphs, (list, tuple))
            or any(not isinstance(text, str) for text in paragraphs)
            or not isinstance(position, (list, tuple)) or len(position) != 2
            or any(type(n) is not int for n in position)
            or type(max_bytes) is not int or max_bytes <= 0):
        raise ValueError('SOURCE_PAGE_INPUT')
    i, offset = position
    if (not 0 <= i <= len(paragraphs) or offset < 0
            or (i == len(paragraphs) and offset != 0)
            or (i < len(paragraphs) and not
                (offset < len(paragraphs[i]) or offset == 0 == len(paragraphs[i])))):
        raise ValueError('SOURCE_PAGE_POSITION')
    page = dict(source=source_ref, start=list(position),
                total_paragraphs=len(paragraphs), parts=[], next=list(position))

    def candidate(end):
        next_pos = [i + 1, 0] if end == len(paragraphs[i]) else [i, end]
        return dict(page, next=None if next_pos[0] == len(paragraphs) else next_pos,
                    parts=page['parts'] + [dict(paragraph=i + 1, start=offset,
                                              end=end, text=paragraphs[i][offset:end])])

    def fits(value):
        return len(page_text(value).encode('utf-8')) <= max_bytes

    while i < len(paragraphs):
        whole = candidate(len(paragraphs[i]))
        if fits(whole):
            page = whole
            i, offset = i + 1, 0
            continue
        low, high = offset, len(paragraphs[i]) - 1
        while low < high:
            middle = (low + high + 1) // 2
            if fits(candidate(middle)):
                low = middle
            else:
                high = middle - 1
        if low > offset:
            return candidate(low)
        if page['parts']:
            return page
        raise ValueError('SOURCE_PAGE_CAPACITY_TOO_SMALL')
    page['next'] = None
    if not fits(page):
        raise ValueError('SOURCE_PAGE_CAPACITY_TOO_SMALL')
    return page
