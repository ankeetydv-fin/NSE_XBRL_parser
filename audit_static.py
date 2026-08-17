import ast
import re
from pathlib import Path

src_dir = Path('src/xbrl')
issues = []

for py_file in src_dir.rglob('*.py'):
    with open(py_file, 'r') as f:
        source = f.read()
    tree = ast.parse(source)
    
    for node in ast.walk(tree):
        # Check for float() calls
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == 'float':
                issues.append(f'{py_file}:{node.lineno}: float() call')
        
        # Check for float literals
        if isinstance(node, ast.Constant) and isinstance(node.value, float):
            # Allow small constants like 0.0, 1.0 but flag others
            if node.value not in (0.0, 1.0, -1.0):
                issues.append(f'{py_file}:{node.lineno}: float literal {node.value}')

print('=== Float checks ===')
for issue in issues:
    print(f'  {issue}')

if not issues:
    print('  CLEAR: No float() calls or float literals in financial logic')

print()
print('=== Financial concept/statement checks ===')
financial_patterns = [
    r'Revenue',
    r'PAT',
    r'ProfitAfterTax',
    r'Assets',
    r'CFO',
    r'CashFlow',
    r'Liabilities',
    r'BalanceSheet',
    r'P&L',
    r'ProfitAndLoss',
    r'statement',
    r'classification',
    r'infer.*label',
    r'llm',
    r'LLM',
    r'aggregat',
    r'ratio',
]

for py_file in src_dir.rglob('*.py'):
    with open(py_file, 'r') as f:
        source = f.read()
    for pattern in financial_patterns:
        matches = list(re.finditer(pattern, source, re.IGNORECASE))
        for m in matches:
            line_no = source[:m.start()].count('\n') + 1
            context = source[max(0,m.start()-50):m.end()+50].replace('\n', ' ')
            print(f'  {py_file}:{line_no}: "{pattern}" -> ...{context}...')

print()
print('=== Phase 3A evidence layer checks ===')
evidence_file = src_dir / 'evidence.py'
evidence_src = evidence_file.read_text() if evidence_file.exists() else ''
evidence_tree = ast.parse(evidence_src) if evidence_src else None

phase3a_issues = []

if evidence_src:
    for forbidden_import in ('arelle', 'openai', 'anthropic', 'edgartools', 'taxonomy', 'sec_edgar'):
        if forbidden_import in evidence_src.lower():
            phase3a_issues.append(f'{evidence_file}: forbidden import/mention "{forbidden_import}"')
    for forbidden_word in ('P&L', 'profit_after_tax', 'ebitda', 'net_profit'):
        if forbidden_word in evidence_src:
            phase3a_issues.append(f'{evidence_file}: forbidden token "{forbidden_word}"')
    if evidence_tree is not None:
        for node in ast.walk(evidence_tree):
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Name) and func.id in ('sum', 'reduce', 'float'):
                    phase3a_issues.append(f'{evidence_file}:{node.lineno}: {func.id}() call')
            if isinstance(node, ast.Import) or isinstance(node, ast.ImportFrom):
                names = [a.name.split('.')[0].lower() for a in node.names]
                for name in names:
                    if name in ('arelle', 'openai', 'anthropic', 'edgartools'):
                        phase3a_issues.append(f'{evidence_file}:{node.lineno}: import {name}')
else:
    phase3a_issues.append(f'{evidence_file}: file missing')

for issue in phase3a_issues:
    print(f'  FAIL: {issue}')
if not phase3a_issues:
    print('  CLEAR: no aggregation, LLM, taxonomy, float, or canonical-label logic in evidence layer')

print()
print('=== Validation layer checks (src/xbrl/validation.py) ===')
validation_file = src_dir / 'validation.py'
validation_issues = []

if validation_file.exists():
    validation_src = validation_file.read_text()
    validation_tree = ast.parse(validation_src)

    for node in ast.walk(validation_tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == 'float':
                validation_issues.append(f'{validation_file}:{node.lineno}: float() call')
            if node.func.id in ('sum', 'reduce'):
                validation_issues.append(f'{validation_file}:{node.lineno}: {node.func.id}() call')
        if isinstance(node, ast.Constant) and isinstance(node.value, float):
            validation_issues.append(f'{validation_file}:{node.lineno}: float literal {node.value}')

    for forbidden in ('infer', 'llm', 'LLM', 'openai', 'anthropic'):
        if forbidden in validation_src:
            validation_issues.append(f'{validation_file}: forbidden token "{forbidden}"')
else:
    validation_issues.append(f'{validation_file}: file missing')

for issue in validation_issues:
    print(f'  FAIL: {issue}')
if not validation_issues:
    print('  CLEAR: validation layer has no float, no sum/aggregation, no inference, no label matching')