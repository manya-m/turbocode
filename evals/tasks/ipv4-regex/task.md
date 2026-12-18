Write a single regular expression (Python `re` syntax) to regex.txt that matches a line containing a valid IPv4
address as a whole token, when used with re.search on each line. Valid: four decimal octets 0-255 separated by dots,
no leading zeros (except "0" itself). The address must not be directly adjacent to another digit, dot, or letter
(e.g. "1.2.3.4.5" and "a1.2.3.4" contain no valid address). The file must contain only the regex on one line.
