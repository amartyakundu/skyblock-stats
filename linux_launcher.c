// Linux AppImage start: Velopack only starts a real program, so this one just hands over to
// skyglass-launch.sh next to it (that script does the copy-out-once work)
#include <libgen.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

int main(int argc, char **argv) {
    char self[PATH_MAX];
    ssize_t length = readlink("/proc/self/exe", self, sizeof(self) - 1);
    if (length < 0) {
        return 127;
    }
    self[length] = 0;
    char script[PATH_MAX];
    snprintf(script, sizeof(script), "%s/skyglass-launch.sh", dirname(self));
    char **args = calloc(argc + 2, sizeof(char *));
    if (args == NULL) {
        return 127;
    }
    args[0] = "/bin/sh";
    args[1] = script;
    for (int i = 1; i < argc; i++) {
        args[i + 1] = argv[i];
    }
    execv("/bin/sh", args);
    return 127;
}
