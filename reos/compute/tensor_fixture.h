// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
namespace re_compute {
constexpr uint32_t SIDE=32, N=SIDE*SIDE, WORDS=3*N;
using Tensor=std::array<int32_t,WORDS>;
inline Tensor fixture() {
    Tensor t{};
    for(uint32_t i=0;i<N;++i) {
        t[i]=static_cast<int32_t>((i*13u+5u)%31u)-15;
        t[N+i]=static_cast<int32_t>((i*7u+3u)%23u)-11;
        t[2*N+i]=-1234567;
    }
    return t;
}
inline Tensor reference(Tensor t) {
    for(uint32_t row=0;row<SIDE;++row)
        for(uint32_t col=0;col<SIDE;++col) {
            int32_t sum=0;
            for(uint32_t k=0;k<SIDE;++k) sum+=t[row*SIDE+k]*t[N+k*SIDE+col];
            t[2*N+row*SIDE+col]=std::max(0,sum);
        }
    return t;
}
}
