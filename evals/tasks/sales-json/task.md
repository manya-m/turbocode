sales.csv lists orders (region, product, amount). Amounts may be formatted like "$1,234.50" and the file may
contain blank lines. Write summary.json with this exact structure:
{"regions": {"<region>": {"total": <float rounded to 2 decimals>, "orders": <int>}}, "grand_total": <float rounded to 2>}
Region names should be trimmed of surrounding whitespace.
