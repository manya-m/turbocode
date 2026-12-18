Convert config.ini to config.json. Rules:
- each [section] becomes a top-level object; keys keep their names
- integer-looking values become JSON integers; yes/no/true/false (any case) become booleans
- keys ending in "_list" become arrays of trimmed strings split on commas (empty items dropped)
- everything else stays a string (trimmed). Lines starting with ; or # are comments.
