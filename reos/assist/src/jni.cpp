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
Java_org_lsiwo_reos_assist_AssistActivity_nativeGenerate(JNIEnv *env,jclass,jbyteArray path,jbyteArray prompt,jint threads,jint tokens,jobject activity) {
    try {
        std::string p,q;
        if (!read(env,path,p) || !read(env,prompt,q)) {
            if (!env->ExceptionCheck()) error(env);
            return nullptr;
        }
        if (!activity || threads<1 || threads>2 || tokens<1 || tokens>32) { error(env); return nullptr; }
        jclass cls=env->GetObjectClass(activity);
        if (!cls) return nullptr;
        jmethodID stop=env->GetMethodID(cls,"shouldStopInference","()Z");
        jmethodID duration=stop ? env->GetMethodID(cls,"reportDecodeDuration","(J)V") : nullptr;
        env->DeleteLocalRef(cls);
        if (!stop || !duration || env->ExceptionCheck()) return nullptr;
        auto cancelled=[&]() {
            if (env->ExceptionCheck()) return true;
            const auto v=env->CallBooleanMethod(activity,stop);
            return env->ExceptionCheck() || v==JNI_TRUE;
        };
        auto report=[&](int64_t ns) {
            if (!env->ExceptionCheck()) env->CallVoidMethod(activity,duration,static_cast<jlong>(ns));
        };
        std::lock_guard<std::mutex> guard(inference_mutex);
        std::ostringstream out,diag;
        if (reassist_generate(p,q,out,diag,threads,tokens,cancelled,report)!=0) { if (!env->ExceptionCheck()) error(env); return nullptr; }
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
