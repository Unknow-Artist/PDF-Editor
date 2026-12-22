# -*- coding: utf-8 -*-
"""
seccomp-bpf für den PDF-Dienst unter Linux (ab 2.1.0) – Positivliste der Systemaufrufe, ohne externe Bibliothek
(kein libseccomp), nur ctypes. Wird von sandbox.apply_linux_self_sandbox als LETZTER Schritt vor dem Laden der
PDF-Engine gesetzt (nach no_new_privs, Landlock und dem Abgeben aller Capabilities).

Aufbau des Filters (klassisches BPF, je Systemaufruf «JEQ nr -> Aktion»):
  1. Architektur prüfen (AUDIT_ARCH_X86_64 bzw. AUDIT_ARCH_AARCH64) – sonst Prozess beenden.
  2. x86_64: x32-Aufrufe (Bit 0x40000000) -> Prozess beenden.
  3. Systemaufrufe mit Argumentprüfung:
       clone          nur mit CLONE_THREAD (Threads); neue Prozesse -> EPERM
       clone3         -> ENOSYS (Argumente liegen im Speicher, nicht prüfbar; glibc fällt auf clone zurück)
       mmap           PROT_WRITE und PROT_EXEC zugleich -> EACCES; PROT_EXEC bei MAP_ANONYMOUS -> EACCES
       mprotect,      JEDES PROT_EXEC -> EACCES (ab 2.1.1): Speicher kann nie nachträglich ausführbar werden,
       pkey_mprotect  auch nicht über den Umweg RW -> RX. Damit gilt W^X auch auf Kerneln ohne PR_SET_MDWE.
                      (Ausführbarer Code entsteht nur durch mmap von Dateien – und es gibt im Dienst keine
                      beschreibbare Datei: Wurzel read-only, RLIMIT_FSIZE 0, memfd_create nicht erlaubt.)
                      Einzige Ausnahme: aarch64 mit bestätigtem MDWE darf genau PROT_READ|PROT_EXEC|PROT_BTI
                      setzen (glibc schaltet so BTI ein; MDWE verhindert dort den Wechsel RW -> RX im Kernel).
       prctl          nur lesende/harmlose Optionen (Namen, Abfragen), sonst EPERM
       ioctl          nur TCGETS/FIONREAD/FIONBIO/FIOCLEX (Python prüft damit Pipes), sonst ENOTTY
  4. Mit Fehlercode abgelehnt (der Dienst prüft genau das selbst, darum kein Beenden): socket, socketpair,
     fork/vfork, execve/execveat -> EACCES bzw. EPERM.
  5. Positivliste (SERVICE_ALLOW) -> erlaubt.
  6. Alles andere -> SECCOMP_RET_KILL_PROCESS (Prozess endet mit SIGSYS, die Oberfläche meldet den Absturz).
Die Positivliste ist EMPIRISCH ermittelt (strace über die gesamte Testreihe, siehe tools/seccomp_trace.py und
docs/SECURITY_LINUX_NIXOS_SANDBOX.md) und enthält nur, was der Python-Dienst mit der Engine wirklich aufruft.
Nicht enthalten sind u. a.: mount/umount2/pivot_root/unshare/setns, ptrace/process_vm_*, bpf/perf_event_open,
init_module/kexec_*/reboot/swapon, keyctl/add_key, io_uring_*, userfaultfd, connect/bind/listen/sendto, kill/tgkill
an fremde Prozesse (kill ganz verboten), chroot, mknod, chmod/chown, setuid-Familie.
"""
import ctypes
import errno
import os
import platform
import struct
import sys

X86_64 = """read:0 write:1 open:2 close:3 stat:4 fstat:5 lstat:6 poll:7 lseek:8 mmap:9 mprotect:10 munmap:11 brk:12 rt_sigaction:13 rt_sigprocmask:14 rt_sigreturn:15 ioctl:16 pread64:17 pwrite64:18 readv:19 writev:20 access:21 pipe:22 select:23 sched_yield:24 mremap:25 msync:26 mincore:27 madvise:28 shmget:29 shmat:30 shmctl:31 dup:32 dup2:33 pause:34 nanosleep:35 getitimer:36 alarm:37 setitimer:38 getpid:39 sendfile:40 socket:41 connect:42 accept:43 sendto:44 recvfrom:45 sendmsg:46 recvmsg:47 shutdown:48 bind:49 listen:50 getsockname:51 getpeername:52 socketpair:53 setsockopt:54 getsockopt:55 clone:56 fork:57 vfork:58 execve:59 exit:60 wait4:61 kill:62 uname:63 semget:64 semop:65 semctl:66 shmdt:67 msgget:68 msgsnd:69 msgrcv:70 msgctl:71 fcntl:72 flock:73 fsync:74 fdatasync:75 truncate:76 ftruncate:77 getdents:78 getcwd:79 chdir:80 fchdir:81 rename:82 mkdir:83 rmdir:84 creat:85 link:86 unlink:87 symlink:88 readlink:89 chmod:90 fchmod:91 chown:92 fchown:93 lchown:94 umask:95 gettimeofday:96 getrlimit:97 getrusage:98 sysinfo:99 times:100 ptrace:101 getuid:102 syslog:103 getgid:104 setuid:105 setgid:106 geteuid:107 getegid:108 setpgid:109 getppid:110 getpgrp:111 setsid:112 setreuid:113 setregid:114 getgroups:115 setgroups:116 setresuid:117 getresuid:118 setresgid:119 getresgid:120 getpgid:121 setfsuid:122 setfsgid:123 getsid:124 capget:125 capset:126 rt_sigpending:127 rt_sigtimedwait:128 rt_sigqueueinfo:129 rt_sigsuspend:130 sigaltstack:131 utime:132 mknod:133 uselib:134 personality:135 ustat:136 statfs:137 fstatfs:138 sysfs:139 getpriority:140 setpriority:141 sched_setparam:142 sched_getparam:143 sched_setscheduler:144 sched_getscheduler:145 sched_get_priority_max:146 sched_get_priority_min:147 sched_rr_get_interval:148 mlock:149 munlock:150 mlockall:151 munlockall:152 vhangup:153 modify_ldt:154 pivot_root:155 _sysctl:156 prctl:157 arch_prctl:158 adjtimex:159 setrlimit:160 chroot:161 sync:162 acct:163 settimeofday:164 mount:165 umount2:166 swapon:167 swapoff:168 reboot:169 sethostname:170 setdomainname:171 iopl:172 ioperm:173 create_module:174 init_module:175 delete_module:176 get_kernel_syms:177 query_module:178 quotactl:179 nfsservctl:180 getpmsg:181 putpmsg:182 afs_syscall:183 tuxcall:184 security:185 gettid:186 readahead:187 setxattr:188 lsetxattr:189 fsetxattr:190 getxattr:191 lgetxattr:192 fgetxattr:193 listxattr:194 llistxattr:195 flistxattr:196 removexattr:197 lremovexattr:198 fremovexattr:199 tkill:200 time:201 futex:202 sched_setaffinity:203 sched_getaffinity:204 set_thread_area:205 io_setup:206 io_destroy:207 io_getevents:208 io_submit:209 io_cancel:210 get_thread_area:211 lookup_dcookie:212 epoll_create:213 epoll_ctl_old:214 epoll_wait_old:215 remap_file_pages:216 getdents64:217 set_tid_address:218 restart_syscall:219 semtimedop:220 fadvise64:221 timer_create:222 timer_settime:223 timer_gettime:224 timer_getoverrun:225 timer_delete:226 clock_settime:227 clock_gettime:228 clock_getres:229 clock_nanosleep:230 exit_group:231 epoll_wait:232 epoll_ctl:233 tgkill:234 utimes:235 vserver:236 mbind:237 set_mempolicy:238 get_mempolicy:239 mq_open:240 mq_unlink:241 mq_timedsend:242 mq_timedreceive:243 mq_notify:244 mq_getsetattr:245 kexec_load:246 waitid:247 add_key:248 request_key:249 keyctl:250 ioprio_set:251 ioprio_get:252 inotify_init:253 inotify_add_watch:254 inotify_rm_watch:255 migrate_pages:256 openat:257 mkdirat:258 mknodat:259 fchownat:260 futimesat:261 newfstatat:262 unlinkat:263 renameat:264 linkat:265 symlinkat:266 readlinkat:267 fchmodat:268 faccessat:269 pselect6:270 ppoll:271 unshare:272 set_robust_list:273 get_robust_list:274 splice:275 tee:276 sync_file_range:277 vmsplice:278 move_pages:279 utimensat:280 epoll_pwait:281 signalfd:282 timerfd_create:283 eventfd:284 fallocate:285 timerfd_settime:286 timerfd_gettime:287 accept4:288 signalfd4:289 eventfd2:290 epoll_create1:291 dup3:292 pipe2:293 inotify_init1:294 preadv:295 pwritev:296 rt_tgsigqueueinfo:297 perf_event_open:298 recvmmsg:299 fanotify_init:300 fanotify_mark:301 prlimit64:302 name_to_handle_at:303 open_by_handle_at:304 clock_adjtime:305 syncfs:306 sendmmsg:307 setns:308 getcpu:309 process_vm_readv:310 process_vm_writev:311 kcmp:312 finit_module:313 sched_setattr:314 sched_getattr:315 renameat2:316 seccomp:317 getrandom:318 memfd_create:319 kexec_file_load:320 bpf:321 execveat:322 userfaultfd:323 membarrier:324 mlock2:325 copy_file_range:326 preadv2:327 pwritev2:328 pkey_mprotect:329 pkey_alloc:330 pkey_free:331 statx:332 io_pgetevents:333 rseq:334 pidfd_send_signal:424 io_uring_setup:425 io_uring_enter:426 io_uring_register:427 open_tree:428 move_mount:429 fsopen:430 fsconfig:431 fsmount:432 fspick:433 pidfd_open:434 clone3:435 close_range:436 openat2:437 pidfd_getfd:438 faccessat2:439 process_madvise:440 epoll_pwait2:441 mount_setattr:442 quotactl_fd:443 landlock_create_ruleset:444 landlock_add_rule:445 landlock_restrict_self:446 memfd_secret:447 process_mrelease:448 futex_waitv:449 set_mempolicy_home_node:450 cachestat:451 fchmodat2:452 map_shadow_stack:453 futex_wake:454 futex_wait:455 futex_requeue:456 statmount:457 listmount:458 lsm_get_self_attr:459 lsm_set_self_attr:460 lsm_list_modules:461"""
AARCH64 = """io_setup:0 io_destroy:1 io_submit:2 io_cancel:3 io_getevents:4 setxattr:5 lsetxattr:6 fsetxattr:7 getxattr:8 lgetxattr:9 fgetxattr:10 listxattr:11 llistxattr:12 flistxattr:13 removexattr:14 lremovexattr:15 fremovexattr:16 getcwd:17 lookup_dcookie:18 eventfd2:19 epoll_create1:20 epoll_ctl:21 epoll_pwait:22 dup:23 dup3:24 fcntl:25 inotify_init1:26 inotify_add_watch:27 inotify_rm_watch:28 ioctl:29 ioprio_set:30 ioprio_get:31 flock:32 mknodat:33 mkdirat:34 unlinkat:35 symlinkat:36 linkat:37 renameat:38 umount2:39 mount:40 pivot_root:41 nfsservctl:42 statfs:43 fstatfs:44 truncate:45 ftruncate:46 fallocate:47 faccessat:48 chdir:49 fchdir:50 chroot:51 fchmod:52 fchmodat:53 fchownat:54 fchown:55 openat:56 close:57 vhangup:58 pipe2:59 quotactl:60 getdents64:61 lseek:62 read:63 write:64 readv:65 writev:66 pread64:67 pwrite64:68 preadv:69 pwritev:70 sendfile:71 pselect6:72 ppoll:73 signalfd4:74 vmsplice:75 splice:76 tee:77 readlinkat:78 newfstatat:79 fstat:80 sync:81 fsync:82 fdatasync:83 sync_file_range2:84 sync_file_range:84 timerfd_create:85 timerfd_settime:86 timerfd_gettime:87 utimensat:88 acct:89 capget:90 capset:91 personality:92 exit:93 exit_group:94 waitid:95 set_tid_address:96 unshare:97 futex:98 set_robust_list:99 get_robust_list:100 nanosleep:101 getitimer:102 setitimer:103 kexec_load:104 init_module:105 delete_module:106 timer_create:107 timer_gettime:108 timer_getoverrun:109 timer_settime:110 timer_delete:111 clock_settime:112 clock_gettime:113 clock_getres:114 clock_nanosleep:115 syslog:116 ptrace:117 sched_setparam:118 sched_setscheduler:119 sched_getscheduler:120 sched_getparam:121 sched_setaffinity:122 sched_getaffinity:123 sched_yield:124 sched_get_priority_max:125 sched_get_priority_min:126 sched_rr_get_interval:127 restart_syscall:128 kill:129 tkill:130 tgkill:131 sigaltstack:132 rt_sigsuspend:133 rt_sigaction:134 rt_sigprocmask:135 rt_sigpending:136 rt_sigtimedwait:137 rt_sigqueueinfo:138 rt_sigreturn:139 setpriority:140 getpriority:141 reboot:142 setregid:143 setgid:144 setreuid:145 setuid:146 setresuid:147 getresuid:148 setresgid:149 getresgid:150 setfsuid:151 setfsgid:152 times:153 setpgid:154 getpgid:155 getsid:156 setsid:157 getgroups:158 setgroups:159 uname:160 sethostname:161 setdomainname:162 getrlimit:163 setrlimit:164 getrusage:165 umask:166 prctl:167 getcpu:168 gettimeofday:169 settimeofday:170 adjtimex:171 getpid:172 getppid:173 getuid:174 geteuid:175 getgid:176 getegid:177 gettid:178 sysinfo:179 mq_open:180 mq_unlink:181 mq_timedsend:182 mq_timedreceive:183 mq_notify:184 mq_getsetattr:185 msgget:186 msgctl:187 msgrcv:188 msgsnd:189 semget:190 semctl:191 semtimedop:192 semop:193 shmget:194 shmctl:195 shmat:196 shmdt:197 socket:198 socketpair:199 bind:200 listen:201 accept:202 connect:203 getsockname:204 getpeername:205 sendto:206 recvfrom:207 setsockopt:208 getsockopt:209 shutdown:210 sendmsg:211 recvmsg:212 readahead:213 brk:214 munmap:215 mremap:216 add_key:217 request_key:218 keyctl:219 clone:220 execve:221 mmap:222 fadvise64:223 swapon:224 swapoff:225 mprotect:226 msync:227 mlock:228 munlock:229 mlockall:230 munlockall:231 mincore:232 madvise:233 remap_file_pages:234 mbind:235 get_mempolicy:236 set_mempolicy:237 migrate_pages:238 move_pages:239 rt_tgsigqueueinfo:240 perf_event_open:241 accept4:242 recvmmsg:243 wait4:260 prlimit64:261 fanotify_init:262 fanotify_mark:263 name_to_handle_at:264 open_by_handle_at:265 clock_adjtime:266 syncfs:267 setns:268 sendmmsg:269 process_vm_readv:270 process_vm_writev:271 kcmp:272 finit_module:273 sched_setattr:274 sched_getattr:275 renameat2:276 seccomp:277 getrandom:278 memfd_create:279 bpf:280 execveat:281 userfaultfd:282 membarrier:283 mlock2:284 copy_file_range:285 preadv2:286 pwritev2:287 pkey_mprotect:288 pkey_alloc:289 pkey_free:290 statx:291 io_pgetevents:292 rseq:293 kexec_file_load:294 clock_gettime64:403 clock_settime64:404 clock_adjtime64:405 clock_getres_time64:406 clock_nanosleep_time64:407 timer_gettime64:408 timer_settime64:409 timerfd_gettime64:410 timerfd_settime64:411 utimensat_time64:412 pselect6_time64:413 ppoll_time64:414 io_pgetevents_time64:416 recvmmsg_time64:417 mq_timedsend_time64:418 mq_timedreceive_time64:419 semtimedop_time64:420 rt_sigtimedwait_time64:421 futex_time64:422 sched_rr_get_interval_time64:423 pidfd_send_signal:424 io_uring_setup:425 io_uring_enter:426 io_uring_register:427 open_tree:428 move_mount:429 fsopen:430 fsconfig:431 fsmount:432 fspick:433 pidfd_open:434 clone3:435 close_range:436 openat2:437 pidfd_getfd:438 faccessat2:439 process_madvise:440 epoll_pwait2:441 mount_setattr:442 quotactl_fd:443 landlock_create_ruleset:444 landlock_add_rule:445 landlock_restrict_self:446 memfd_secret:447 process_mrelease:448 futex_waitv:449 set_mempolicy_home_node:450 cachestat:451 fchmodat2:452 map_shadow_stack:453 futex_wake:454 futex_wait:455 futex_requeue:456 statmount:457 listmount:458 lsm_get_self_attr:459 lsm_set_self_attr:460 lsm_list_modules:461"""

AUDIT_ARCH = {"x86_64": 0xC000003E, "aarch64": 0xC00000B7}
X32_SYSCALL_BIT = 0x40000000
SECCOMP_RET_KILL_PROCESS = 0x80000000
SECCOMP_RET_ERRNO = 0x00050000
SECCOMP_RET_ALLOW = 0x7FFF0000
PR_SET_NO_NEW_PRIVS, PR_GET_SECCOMP, PR_SET_SECCOMP, SECCOMP_MODE_FILTER = 38, 21, 22, 2
CLONE_THREAD = 0x00010000
PROT_READ, PROT_WRITE, PROT_EXEC, PROT_BTI = 0x1, 0x2, 0x4, 0x10
MAP_ANONYMOUS = 0x20                     # gleich auf x86_64 und aarch64
# BPF-Befehle (linux/filter.h)
BPF_LD_W_ABS, BPF_JEQ_K, BPF_JGE_K, BPF_JSET_K, BPF_AND_K, BPF_RET_K = 0x20, 0x15, 0x35, 0x45, 0x54, 0x06
OFF_NR, OFF_ARCH = 0, 4


def OFF_ARG(i):
    return 16 + 8 * i                  # unteres 32-Bit-Wort (Little Endian)


class SeccompError(Exception):
    pass


def _parse(table):
    return {k: int(v) for k, v in (x.split(":") for x in table.split())}


TABLES = {"x86_64": _parse(X86_64), "aarch64": _parse(AARCH64)}


def current_arch():
    """Architektur des laufenden Kernels/Prozesses – nur 64 Bit x86_64 und aarch64 (sonst SeccompError)."""
    m = platform.machine().lower()
    m = {"amd64": "x86_64", "arm64": "aarch64"}.get(m, m)
    if m not in TABLES or struct.calcsize("P") != 8 or sys.byteorder != "little":
        raise SeccompError("seccomp-Filter für diese Architektur nicht vorhanden (%s) – der PDF-Dienst startet nicht"
                           % m)
    return m


def syscall_nr(name, arch=None):
    nr = TABLES[arch or current_arch()].get(name)
    if nr is None:
        raise SeccompError("Systemaufruf %s auf %s unbekannt" % (name, arch or current_arch()))
    return nr


# --------------------------------------------------------------------------
# Richtlinien
# --------------------------------------------------------------------------
# Positivliste des Dienstes – ERMITTELT mit tools/seccomp_trace.py (strace über die ganze Testreihe), Stand 2.1.0.
# Gemessen (tools/seccomp_trace.py, ganze Testreihe, 84 Dienst-Starts, 14.12.2026, Ubuntu 24.04/glibc 2.39,
# Python 3.13): genau diese Aufrufe NACH dem letzten Einrichtungsschritt (ioctl/prctl/mmap/mprotect mit eigener
# Argumentprüfung, siehe build()). socket/connect stammen nur aus den eigenen Sperrproben -> nicht erlaubt.
SERVICE_MEASURED = ("brk", "close", "exit_group", "fstat", "futex", "getdents64", "getpid", "getrandom", "lseek",
                    "lstat", "mremap", "munmap", "newfstatat", "openat", "prlimit64", "read", "readlink",
                    "rt_sigaction", "stat", "uname", "write")
# Reserve (begründet, ausschliesslich prozesslokal, ohne Wirkung nach aussen): Wege, die die Tests nicht treffen,
# andere glibc-/Python-Versionen (NixOS) und aarch64 (dort *at-Varianten statt stat/lstat/readlink).
SERVICE_RESERVE = (
    "readlinkat", "faccessat", "faccessat2", "access", "statx", "fstatfs",   # Dateiabfragen (glibc-Varianten)
    "pread64", "fcntl", "dup", "dup3", "getcwd", "fadvise64",               # Lesen/Deskriptoren (Python-io)
    "madvise", "rt_sigprocmask", "rt_sigreturn", "sigaltstack", "restart_syscall",   # Speicher/Signale
    "clock_gettime", "clock_getres", "gettimeofday", "nanosleep", "clock_nanosleep", "times", "getrusage",
    "sched_yield", "sched_getaffinity", "sysinfo",                          # Zeit, Prozessorzahl (Engine-Threads)
    "gettid", "getuid", "geteuid", "getgid", "getegid", "getppid",          # Selbstauskunft
    "set_robust_list", "rseq", "exit",                                      # Threads (clone nur mit CLONE_THREAD)
)
SERVICE_ALLOW = SERVICE_MEASURED + SERVICE_RESERVE

# Erlaubte prctl-Optionen (Argument 0): nur Abfragen und Threadnamen
PRCTL_ALLOW = (
    15,            # PR_SET_NAME (Threadname, pthread_setname_np)
    16,            # PR_GET_NAME
    21,            # PR_GET_SECCOMP (Selbstprüfung)
    66,            # PR_GET_MDWE (Selbstprüfung W^X – gemessen)
)
# Erlaubte ioctl-Anfragen (Argument 1): Python prüft damit Pipes (isatty) und setzt Deskriptor-Eigenschaften
IOCTL_ALLOW = (0x5401,     # TCGETS (isatty – gemessen)
               0x5421,     # FIONBIO (gemessen)
               0x5451,     # FIOCLEX (os.set_inheritable)
               0x5450)     # FIONCLEX
SERVICE_ERRNO = {
    "socket": errno.EACCES, "socketpair": errno.EACCES,       # kein Netz, keine neuen Kanäle (Probe: «verweigert»)
    "fork": errno.EPERM, "vfork": errno.EPERM,                # keine neuen Prozesse (Probe «Programmstart»)
    "execve": errno.EPERM, "execveat": errno.EPERM,           # kein anderes Programm laden
    "clone3": errno.ENOSYS,                                   # nicht prüfbar -> glibc fällt auf clone zurück
}
SERVICE_POLICY = {"name": "PDF-Dienst", "allow": SERVICE_ALLOW, "errno": SERVICE_ERRNO, "clone_threads_only": True,
                  "wx": ("mmap", "mprotect", "pkey_mprotect"), "prctl": PRCTL_ALLOW, "ioctl": IOCTL_ALLOW}

# Wächter: tut nichts ausser auf den Dienst warten
# Wächter: tut nichts ausser auf den Dienst warten (gemessen: close, wait4, exit_group)
WAITER_POLICY = {"name": "Wächter", "allow": ("wait4", "close", "exit_group", "exit", "rt_sigreturn",
                                              "restart_syscall", "brk", "munmap", "futex"),
                 "errno": {"clone3": errno.ENOSYS}, "clone_threads_only": False, "wx": ("mmap",),
                 "prctl": (21,), "ioctl": ()}


# --------------------------------------------------------------------------
# BPF-Programm
# --------------------------------------------------------------------------
def _i(code, jt, jf, k):
    return (code, jt, jf, k & 0xFFFFFFFF)


def build(policy, arch=None):
    """BPF-Programm (Liste von (code, jt, jf, k)) für eine Richtlinie. Unbekannte Namen -> SeccompError."""
    arch = arch or current_arch()
    table = TABLES[arch]
    kill, allow = SECCOMP_RET_KILL_PROCESS, SECCOMP_RET_ALLOW

    def nr(name):
        if name not in table:
            raise SeccompError("Systemaufruf %s auf %s unbekannt" % (name, arch))
        return table[name]
    p = [_i(BPF_LD_W_ABS, 0, 0, OFF_ARCH), _i(BPF_JEQ_K, 1, 0, AUDIT_ARCH[arch]), _i(BPF_RET_K, 0, 0, kill),
         _i(BPF_LD_W_ABS, 0, 0, OFF_NR)]
    if arch == "x86_64":
        p += [_i(BPF_JGE_K, 0, 1, X32_SYSCALL_BIT), _i(BPF_RET_K, 0, 0, kill)]
    handled = set()

    def block(name, body):
        if name not in table:                     # z. B. pkey_mprotect fehlt nie, vfork gibt es auf aarch64 nicht
            return
        handled.add(name)
        p.append(_i(BPF_JEQ_K, 0, len(body), table[name]))
        p.extend(body)
    # clone: nur Threads
    if "clone" in policy["allow"] or policy.get("clone_threads_only"):
        if policy.get("clone_threads_only"):
            block("clone", [_i(BPF_LD_W_ABS, 0, 0, OFF_ARG(0)), _i(BPF_JSET_K, 0, 1, CLONE_THREAD),
                            _i(BPF_RET_K, 0, 0, allow), _i(BPF_RET_K, 0, 0, SECCOMP_RET_ERRNO | errno.EPERM)])
    # W^X (ab 2.1.1 auch ohne MDWE gleichwertig):
    #   mmap: nie zugleich beschreibbar und ausführbar; ausführbar nur dateigebunden (nicht MAP_ANONYMOUS)
    #   mprotect/pkey_mprotect: nie ausführbar machen (sperrt RW -> RX, den Weg, den «kein W+X zugleich» offen lässt)
    deny = _i(BPF_RET_K, 0, 0, SECCOMP_RET_ERRNO | errno.EACCES)
    for name in policy.get("wx", ()):
        if name == "mmap":
            block(name, [_i(BPF_LD_W_ABS, 0, 0, OFF_ARG(2)),           # 0  prot
                         _i(BPF_JSET_K, 0, 4, PROT_EXEC),              # 1  nicht ausführbar -> 6
                         _i(BPF_JSET_K, 4, 0, PROT_WRITE),             # 2  W+X -> 7
                         _i(BPF_LD_W_ABS, 0, 0, OFF_ARG(3)),           # 3  flags
                         _i(BPF_JSET_K, 2, 0, MAP_ANONYMOUS),          # 4  anonym + X -> 7
                         _i(BPF_RET_K, 0, 0, allow),                   # 5  dateigebunden R+X (Bibliotheken)
                         _i(BPF_RET_K, 0, 0, allow),                   # 6  nicht ausführbar
                         deny])                                        # 7
        else:                                                          # mprotect, pkey_mprotect: prot = Argument 2
            bti = PROT_READ | PROT_EXEC | PROT_BTI if policy.get("bti_exec_ok") else 0xFFFFFFFF   # sonst nie wahr
            block(name, [_i(BPF_LD_W_ABS, 0, 0, OFF_ARG(2)),           # 0
                         _i(BPF_JEQ_K, 2, 0, bti),                     # 1  nur aarch64 + MDWE -> 4
                         _i(BPF_JSET_K, 0, 1, PROT_EXEC),              # 2  ausführbar -> 3, sonst 4
                         deny,                                         # 3
                         _i(BPF_RET_K, 0, 0, allow)])                  # 4
    # prctl: Positivliste der Optionen
    body = [_i(BPF_LD_W_ABS, 0, 0, OFF_ARG(0))]
    for opt in policy.get("prctl", ()):
        body += [_i(BPF_JEQ_K, 0, 1, opt), _i(BPF_RET_K, 0, 0, allow)]
    body.append(_i(BPF_RET_K, 0, 0, SECCOMP_RET_ERRNO | errno.EPERM))
    block("prctl", body)
    # ioctl: Positivliste der Anfragen
    body = [_i(BPF_LD_W_ABS, 0, 0, OFF_ARG(1))]
    for req in policy.get("ioctl", ()):
        body += [_i(BPF_JEQ_K, 0, 1, req), _i(BPF_RET_K, 0, 0, allow)]
    body.append(_i(BPF_RET_K, 0, 0, SECCOMP_RET_ERRNO | errno.ENOTTY))
    block("ioctl", body)
    for name, err in sorted(policy.get("errno", {}).items()):
        if name in table and name not in handled:
            handled.add(name)
            p += [_i(BPF_JEQ_K, 0, 1, table[name]), _i(BPF_RET_K, 0, 0, SECCOMP_RET_ERRNO | err)]
    for name in sorted(set(policy["allow"])):
        if name in handled:
            continue
        if name not in table:
            if arch != "x86_64" and name in X86_ONLY:          # gibt es auf aarch64 nicht (z. B. open, stat)
                continue
            raise SeccompError("Systemaufruf %s auf %s unbekannt" % (name, arch))
        handled.add(name)
        p += [_i(BPF_JEQ_K, 0, 1, nr(name)), _i(BPF_RET_K, 0, 0, allow)]
    p.append(_i(BPF_RET_K, 0, 0, kill))
    if len(p) > 4096:
        raise SeccompError("seccomp-Programm zu lang (%d Befehle)" % len(p))
    return p


# x86_64-Altaufrufe ohne aarch64-Gegenstück (dort über *at-Varianten, die ebenfalls in der Liste stehen)
X86_ONLY = {"open", "stat", "lstat", "access", "readlink", "getdents", "dup2", "pipe", "poll", "select", "unlink",
            "rename", "mkdir", "rmdir", "arch_prctl", "time", "getpgrp", "epoll_wait", "fork", "vfork", "alarm",
            "pause", "chmod", "chown", "lchown", "utime", "utimes", "futimesat", "creat", "link", "symlink",
            "uselib", "eventfd", "signalfd", "inotify_init", "epoll_create", "sysfs", "ustat", "getrlimit",
            "setrlimit"}


class _SockFprog(ctypes.Structure):
    _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]


def install(policy, mdwe_active=False):
    """Filter für den eigenen Prozess (alle künftigen Threads erben ihn) setzen und bestätigen. Fehler -> SeccompError.
    mdwe_active: PR_SET_MDWE ist bestätigt aktiv – nur dann darf aarch64 BTI-Code ausführbar schalten (glibc)."""
    if mdwe_active and current_arch() == "aarch64":
        policy = dict(policy, bti_exec_ok=True)
    prog = build(policy)
    raw = b"".join(struct.pack("=HBBI", *ins) for ins in prog)
    buf = ctypes.create_string_buffer(raw, len(raw))
    fprog = _SockFprog(len(prog), ctypes.cast(buf, ctypes.c_void_p))
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.restype = ctypes.c_int
    if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
        raise SeccompError("no_new_privs: %s" % os.strerror(ctypes.get_errno()))
    if libc.prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, ctypes.byref(fprog), 0, 0) != 0:
        raise SeccompError("seccomp-Filter (%s) nicht gesetzt: %s" % (policy["name"], os.strerror(ctypes.get_errno())))
    if libc.prctl(PR_GET_SECCOMP, 0, 0, 0, 0) != SECCOMP_MODE_FILTER:
        raise SeccompError("seccomp-Filter (%s) nicht bestätigt" % policy["name"])
    return len(prog)


def describe(policy, arch=None):
    """Lesbare Zusammenfassung (Dokumentation, Tests)."""
    arch = arch or current_arch()
    return {"arch": arch, "allow": sorted(n for n in policy["allow"] if n in TABLES[arch]),
            "errno": {k: errno.errorcode.get(v, v) for k, v in policy.get("errno", {}).items()},
            "prctl": list(policy.get("prctl", ())), "ioctl": ["0x%X" % r for r in policy.get("ioctl", ())],
            "clone_threads_only": bool(policy.get("clone_threads_only")), "wx": list(policy.get("wx", ())),
            "instructions": len(build(policy, arch))}
