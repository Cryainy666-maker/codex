"""TEST ONLY: explicit synthetic verdicts; never imported by production runtime."""
def approve_synthetic_quality(q):
    for row in q['segments']:
        row['checks'] = {k: 'pass' for k in row['checks']}
        row['observation'] = ('SYNTHETIC program fixture: source evidence and character response link; framing shows the paper; '
            'holding is executable; hand and position persist; original speech windows remain; wording names the necessary action. '
            'No actual creative, media or user approval.')
    for row in q['episodes']:
        row['status'] = 'pass'
        row['observation'] = ('SYNTHETIC program fixture: read only this task adopted segment range in order; '
            'first/middle/last comparison does not replace full coverage. Evidence response and sound links remain. '
            'Not an assertion of real episode creative quality.')
