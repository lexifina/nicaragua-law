"""Reference texts named by the boundary provision of the Constitution (art. 17).

    python -X utf8 tools/constitution/append.py SRC_DIR [--write REPO_DIR]

Article 17 of the Constitution names the Treaty of Limits between Nicaragua and Costa Rica of 1858, the Cleveland
Award of 1888, the awards of the engineer-umpire E. P. Alexander (1897-1900) and the judgments of the International
Court of Justice of 8 October 2007, 19 November 2012 and 2 February 2018. This script downloads the official
publications into SRC_DIR (skipping files already there), extracts their text with poppler's `pdftotext`
(-enc UTF-8, reading order), cleans page numbers, running heads and editorial footnotes (from the rule
_____ to the foot of the page), and with --write recreates
under REPO_DIR/international/:

  treaty-of-limits-1858/        preambulo.md, articulo-001..012.md, cierre.md (Spanish text)
  cleveland-award-1888/         award.md (the award of 22 March 1888)
  alexander-awards/             award-1-1897-09-30.md .. award-4-1899-07-26.md
  icj-judgment-2007-nicaragua-v-honduras/    operative-clause.md (para. 321)
  icj-judgment-2012-nicaragua-v-colombia/    operative-clause.md (para. 251, French)
  icj-judgment-2018-costa-rica-v-nicaragua/  operative-clause.md (para. 205)

Each folder's README.md is written by hand and not touched here. Every paragraph written is checked against a second
extraction of the same PDF (`pdftotext -raw`), comparing text with whitespace and hyphens removed (a paragraph joined
across a page break is checked line by line, in order); the script prints
"N/N match" per instrument and exits non-zero on any mismatch. One commit per instrument was made, oldest first.
Standard library only (plus the pdftotext executable).
"""
import hashlib
import os
import re
import subprocess
import sys
import urllib.request

RIAA = 'https://legal.un.org/riaa/cases/vol_XXVIII/'
ICJS = 'https://legal.un.org/icjsummaries/documents/'
SOURCES = {
    'treaty': 'https://faolex.fao.org/docs/pdf/bi-198591.pdf',
    'cleveland': RIAA + '189-213.pdf',
    'alex1': RIAA + '215-222.pdf',
    'alex2': RIAA + '223-225.pdf',
    'alex3': RIAA + '227-230.pdf',
    'alex4': RIAA + '231-236.pdf',
    'icj2007': ICJS + 'english/st_leg_serf1_add3.pdf',
    'icj2012': ICJS + 'french/st_leg_serf1_add5.pdf',
    'icj2018': ICJS + 'english/st_leg_serf1_add7.pdf',
}
HEADS = r'(COSTA RICA/NICARAGUA|VALIDITY OF THE TREATY OF LIMITS OF 1858|AWARD OF \d+ [A-Z]+ \d{4})'
RUNNING = re.compile(r'^(\d{1,4} )?' + HEADS + r'( \d{1,4})?$|^\d{1,4}$')


def fetch(key, src):
    path = os.path.join(src, key + '.pdf')
    if not os.path.exists(path):
        req = urllib.request.Request(SOURCES[key], headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=180) as r, open(path, 'wb') as f:
            f.write(r.read())
    return path


def pdftext(path, mode=None):
    args = ['pdftotext', '-enc', 'UTF-8'] + ([mode] if mode else []) + [path, '-']
    return subprocess.run(args, capture_output=True, check=True).stdout.decode('utf-8')


def clean_lines(text, footnotes=True):
    out, in_fn = [], False
    for line in text.replace('\f', '\n').split('\n'):
        s = line.strip()
        if RUNNING.match(s):
            in_fn = False  # a footnote block runs to the foot of its page
            continue
        if not s or in_fn:
            continue
        if footnotes and re.match(r'^_{5,}$', s):
            in_fn = True
            continue
        out.append(re.sub(r'∗+', '', s).strip())
    return out


def span(lines, start, end, include_end=True):
    i = next(n for n, l in enumerate(lines) if re.search(start, l))
    j = next(n for n, l in enumerate(lines) if n > i and re.search(end, l))
    return lines[i:j + 1 if include_end else j]


FOOTREF = {}  # paragraph with a footnote reference removed -> as extracted
JOINS = {}  # paragraph joined across a page break -> its extracted lines


def paragraphs(lines, join_upper=False):
    paras, pieces = [], []
    for l in lines:
        if paras and not re.search(r'[.;:!?”"»]$', paras[-1]) and (
                l[0].islower() or (join_upper and re.search(r'[A-Za-z,]$', paras[-1]) and not l.isupper())):
            paras[-1] += ' ' + l
            pieces[-1].append(l)
        else:
            paras.append(l)
            pieces.append([l])
    for p, pc in zip(paras, pieces):
        if len(pc) > 1:
            JOINS[p] = pc
    return paras


def norm(s):
    return re.sub(r'[\s\-‑­]+', '', s)


def verify(name, paras, pdf):
    raw = norm(' '.join(clean_lines(pdftext(pdf, '-raw'), footnotes=False)))
    checks = []
    for p in paras:
        if p.startswith('|'):
            checks += [' '.join(c.strip() for c in row.strip('|').split('|')) for row in p.split('\n')[2:]]
        else:
            checks.append(FOOTREF.get(p, p))
    ok = joined = 0
    for c in checks:
        if norm(c) in raw:
            ok += 1
        elif c in JOINS:  # each extracted line found, in order (page heads and footnotes lie between)
            pos = 0
            for piece in JOINS[c]:
                pos = raw.find(norm(piece), pos)
                if pos < 0:
                    break
            if pos >= 0:
                ok += 1
                joined += 1
    print(f'{name}: {ok}/{len(checks)} match ({joined} joined across a page break)')
    return ok == len(checks)


def coord_table(paras):
    """Turn the two flattened lines of a coordinate table (latitudes, longitudes) back into a Markdown table."""
    out = []
    for p in paras:
        if out and p.startswith('Longitude ouest ') and out[-1].startswith('Latitude nord '):
            lat = re.findall(r'(\d+)\. (\d+° \d+’ [\d,]+”)', out[-1])
            lon = re.findall(r'\d+° \d+’ [\d,]+”', p)
            assert len(lat) == len(lon) == 6, (lat, lon)
            out[-1] = '\n'.join(['| Point | Latitude nord | Longitude ouest |', '|---|---|---|'] +
                                 [f'| {n}. | {a} | {b} |' for (n, a), b in zip(lat, lon)])
        else:
            out.append(p)
    return out


def build(src):
    docs = {}
    p = fetch('treaty', src)
    t = clean_lines(pdftext(p))
    body = paragraphs(t)
    files, cur = {}, 'preambulo.md'
    files[cur] = []
    for para in body:
        m = re.match(r'^Articulo ([IVX]+)$', para)
        if m:
            n = {'I': 1, 'II': 2, 'III': 3, 'IV': 4, 'V': 5, 'VI': 6, 'VII': 7, 'VIII': 8, 'IX': 9, 'X': 10,
                 'XI': 11, 'XII': 12}[m[1]]
            cur = f'articulo-{n:03d}.md'
            files[cur] = [f'# Artículo {m[1]}']
            continue
        if para.startswith('En fe de lo cual'):
            cur = 'cierre.md'
            files[cur] = []
        files[cur].append(para)
    docs['treaty-of-limits-1858'] = (files, p)

    p = fetch('cleveland', src)
    paras = paragraphs(span(clean_lines(pdftext(p)), r'^Grover Cleveland, President', r'^GROVER CLEVELAND\.$'))
    docs['cleveland-award-1888'] = ({'award.md': ['# Award of 22 March 1888'] + paras}, p)

    alex = {}
    spec = [('alex1', 'award-1-1897-09-30.md', 'First award, 30 September 1897', r'^SAN JUAN DEL NORTE, NICARAGUA',
             r'^E\. P\. ALEXANDER\.$', True),
            ('alex2', 'award-2-1897-12-20.md', 'Second award, 20 December 1897', r'^Second award rendered', None, True),
            ('alex3', 'award-3-1898-03-22.md', 'Third award, 22 March 1898', r'^Third award rendered', None, True),
            ('alex4', 'award-4-1899-07-26.md', 'Fourth award, 26 July 1899', r'^Fourth Award made',
             r'^The shore line of Lake Nicaragua, at the level', True)]
    for key, fn, title, start, end, inc in spec:
        p = fetch(key, src)
        lines = clean_lines(pdftext(p))
        lines = span(lines, start, end, inc) if end else lines[next(n for n, l in enumerate(lines)
                                                                    if re.search(start, l)):]
        paras = paragraphs(lines, join_upper=True)
        if key == 'alex4':  # drop the reference to the edition's footnote 1 (a source citation)
            fixed = paras[-1].replace('treaty of 18581.', 'treaty of 1858.')
            FOOTREF[fixed] = paras[-1]
            paras[-1] = fixed
        alex[fn] = (['# ' + title] + paras, p)
    docs['alexander-awards'] = ({k: v[0] for k, v in alex.items()}, [v[1] for v in alex.values()])

    for key, folder, start, end, title in [
            ('icj2007', 'icj-judgment-2007-nicaragua-v-honduras', r'^Paragraph 321 of the judgment reads',
             r'^AGAINST: Judge Parra-Aranguren', 'Operative clause (para. 321)'),
            ('icj2012', 'icj-judgment-2012-nicaragua-v-colombia', r'^Le dispositif de l’arrêt \(par\. 251\)',
             r'^Rejette la demande formulée par la République du Nicaragua dans ses conclusions finales',
             'Dispositif (par. 251)'),
            ('icj2018', 'icj-judgment-2018-costa-rica-v-nicaragua', r'^Operative Part \(para\. 205\)',
             r'^Decides that the maritime boundary between the Republic of Costa Rica and the Republic of Nicaragua'
             r' in the Pacific', 'Operative clause (para. 205)')]:
        p = fetch(key, src)
        lines = span(clean_lines(pdftext(p), footnotes=False), start, end)[1:]
        lines = [l for l in lines if l not in ('“ . . .', '«...', '“...')]
        lines[-1] = lines[-1].rstrip('”»').rstrip()
        docs[folder] = ({'operative-clause.md': ['# ' + title] + coord_table(paragraphs(lines))}, p)
    return docs


def main():
    src = sys.argv[1]
    repo = sys.argv[sys.argv.index('--write') + 1] if '--write' in sys.argv else None
    os.makedirs(src, exist_ok=True)
    docs = build(src)
    ok = True
    for folder, (files, pdfs) in docs.items():
        pdfs = pdfs if isinstance(pdfs, list) else [pdfs]
        if folder == 'alexander-awards':
            for (fn, paras), pdf in zip(files.items(), pdfs):
                ok &= verify(folder + '/' + fn, paras[1:], pdf)
        else:
            allp = [x for v in files.values() for x in v if not x.startswith('# ')]
            ok &= verify(folder, allp, pdfs[0])
        for pdf in pdfs:
            print('  sha256', os.path.basename(pdf), hashlib.sha256(open(pdf, 'rb').read()).hexdigest())
        if repo:
            d = os.path.join(repo, 'international', folder)
            os.makedirs(d, exist_ok=True)
            for fn, paras in files.items():
                with open(os.path.join(d, fn), 'w', encoding='utf-8', newline='\n') as f:
                    f.write('\n\n'.join(paras) + '\n')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
