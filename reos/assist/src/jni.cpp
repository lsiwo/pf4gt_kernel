// SPDX-License-Identifier: Apache-2.0
#include "inference.h"
#include <jni.h>
#include <mutex>
#include <sstream>
#include <string>
namespace {
std::mutex inference_mutex;
void error(JNIEnv *env) {
    jclass cls=env->FindClass("java/io/IOException");
    if (cls) env->ThrowNew(cls,"Local inference failed; check model and resource limits.");
}
bool read(JNIEnv *env,jbyteArray bytes,std::string &s) {
    if (!bytes) return false;
    jsize n=env->GetArrayLength(bytes);
    if (n<=0 || n>4096) return false;
    s.resize(n);
    env->GetByteArrayRegion(bytes,0,n,reinterpret_cast<jbyte *>(s.data()));
    return !env->ExceptionCheck() && s.find('\0')==std::string::npos;
}
}
extern "C" JNIEXPORT jbyteArray JNICALL
Java_org_lsiwo_reos_assist_AssistActivity_nativeGenerate(JNIEnv *env,jclass,jbyteArray path,jbyteArray prompt) {
    try {
        std::string p,q;
        if (!read(env,path,p) || !read(env,prompt,q)) {
            if (!env->ExceptionCheck()) error(env);
            return nullptr;
        }
        std::lock_guard<std::mutex> guard(inference_mutex);
        std::ostringstream out,diag;
        if (reassist_generate(p,q,out,diag)!=0) { error(env); return nullptr; }
        auto result=out.str();
        if (result.empty() || result.size()>131073) { error(env); return nullptr; }
        auto bytes=env->NewByteArray(static_cast<jsize>(result.size()));
        if (bytes) env->SetByteArrayRegion(bytes,0,static_cast<jsize>(result.size()),
                                           reinterpret_cast<const jbyte *>(result.data()));
        return bytes;
    } catch (...) {
        if (!env->ExceptionCheck()) error(env);
        return nullptr;
    }
}
