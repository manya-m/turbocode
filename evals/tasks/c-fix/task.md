`make && ./stats data.txt` should print the sum and maximum of the integers in data.txt (one per line) as
"sum=<sum> max=<max>". The build currently fails and the logic is buggy. Fix stats.c (and the Makefile if needed).
It must work for negative numbers and for any number of lines.
