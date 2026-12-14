#!/usr/bin/env bash
set -euo pipefail

shared_file=$1
input=$2
root_environment=$3
xxhash_library_dir=$4
export PATH=/usr/bin:/bin
export LD_LIBRARY_PATH="$xxhash_library_dir"
test -r "$shared_file"
hostname -f
uname -sm
awk -F= '/^PRETTY_NAME=/{print}' /etc/os-release
awk -F': *' '/^model name/{print $2; exit}' /proc/cpuinfo
awk '/^Cpus_allowed_list:/{print}' /proc/self/status
cgroup="/sys/fs/cgroup$(awk -F: '$1 == 0 {print $3}' /proc/self/cgroup)"
for metric in cpu.max memory.max; do
    if test -r "$cgroup/$metric"; then
        printf '%s ' "$metric"
        cat "$cgroup/$metric"
    fi
done
df -PT .
command -v apptainer || true
test -r /cvmfs/cms.cern.ch/cmsset_default.sh
test -n "${X509_USER_PROXY:-}"
test -r "$X509_USER_PROXY"
export XRD_LOGLEVEL=Error XRD_REQUESTTIMEOUT=12 XRD_CONNECTIONWINDOW=5 XRD_CONNECTIONRETRY=1
timeout 30 xrdfs cmsxrootd.fnal.gov stat "$input"
source "$root_environment"
export IC_PREFLIGHT_INPUT="root://cmsxrootd.fnal.gov/$input"
timeout 90 root -l -b -q "$shared_file"
