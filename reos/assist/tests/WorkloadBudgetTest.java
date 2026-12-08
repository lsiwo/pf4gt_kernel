// SPDX-License-Identifier: Apache-2.0
package org.lsiwo.reos.assist;
public final class WorkloadBudgetTest {
    public static void main(String[] args) {
        int[][] expected={{0,2,32},{1,1,24},{2,1,12}};
        for(int[] row:expected) {
            WorkloadBudget b=WorkloadBudget.forStatus(row[0]);
            if(b.blocked||b.threads!=row[1]||b.tokens!=row[2]) throw new AssertionError("budget "+row[0]);
        }
        for(int s:new int[]{-1,3,4,5,6,7,Integer.MAX_VALUE}) {
            WorkloadBudget b=WorkloadBudget.forStatus(s);
            if(!b.blocked||b.threads!=0||b.tokens!=0) throw new AssertionError("unsafe "+s);
        }
    }
}
