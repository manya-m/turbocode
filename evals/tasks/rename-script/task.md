Write an executable bash script normalize.sh that takes a directory argument and recursively renames every file
whose extension is .jpg/.jpeg in any letter case (e.g. .JPG, .Jpeg, .jpeg) so the extension becomes lowercase ".jpg".
File and folder names may contain spaces. Leave all other files alone. If the target name already exists,
do not overwrite it: print "skip: <original path>" and continue.
