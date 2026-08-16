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