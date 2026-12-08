// SPDX-License-Identifier: Apache-2.0
package org.lsiwo.reos.assist;

/** Conservative app-local CPU budget; never modifies clocks, voltages, or thermal protections. */
final class WorkloadBudget {
    final int threads,tokens;
    final boolean blocked;
    private WorkloadBudget(int threads,int tokens,boolean blocked) {
        this.threads=threads; this.tokens=tokens; this.blocked=blocked;
    }
    static WorkloadBudget forStatus(int status) {
        // Android PowerManager thermal constants: NONE=0, LIGHT=1, MODERATE=2, SEVERE=3.
        if(status==0) return new WorkloadBudget(2,32,false);
        if(status==1) return new WorkloadBudget(1,24,false);
        if(status==2) return new WorkloadBudget(1,12,false);
        return new WorkloadBudget(0,0,true);
    }
}
