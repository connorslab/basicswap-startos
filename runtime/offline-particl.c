/* Run the local Particl wallet with no P2P listeners or outgoing connections.
 * Incoming loopback wallet RPC and ZMQ replies on established sockets still work.
 * The kernel filter is inherited across exec and cannot be removed by the daemon.
 */
#include <errno.h>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <unistd.h>

int main(int argc, char **argv) {
    struct sock_filter rules[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, arch)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, AUDIT_ARCH_X86_64, 1, 0),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JGE | BPF_K, 0x40000000, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, __NR_connect, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | EACCES),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW)
    };
    struct sock_fprog program = {sizeof(rules) / sizeof(rules[0]), rules};
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) ||
        prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &program)) {
        perror("offline wallet protection");
        return 1;
    }
    char *opts[] = {"-networkactive=0", "-connect=0", "-listen=0", "-discover=0",
                    "-dnsseed=0", "-fixedseeds=0", "-listenonion=0", "-natpmp=0",
                    "-upnp=0", "-staking=0", "-i2pacceptincoming=0"};
    size_t count = sizeof(opts)/sizeof(opts[0]);
    char **args = calloc(argc + count + 1, sizeof(char *));
    if (!args) return 1;
    for (int i=0; i<argc; ++i) args[i] = argv[i];
    for (size_t i=0; i<count; ++i) args[argc+i] = opts[i];
    execv("/opt/coins/particl/particld.real", args);
    perror("starting offline wallet");
    return 1;
}
