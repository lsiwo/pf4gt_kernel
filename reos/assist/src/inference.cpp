// SPDX-License-Identifier: Apache-2.0
// Local text continuation prototype using the public llama.cpp library API.
#include "llama.h"
#include "inference.h"
#include <cstdio>
#include <chrono>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <string>
#include <vector>

namespace {
constexpr int kContext = 512;
constexpr int kMaxGenerate = 32;
constexpr int kMaxThreads = 2;
constexpr std::uintmax_t kMaxModel = 2ULL * 1024 * 1024 * 1024;
struct Backend {
    Backend() { llama_backend_init(); }
    ~Backend() { llama_backend_free(); }
};
void batch_token(llama_batch_ext *batch, llama_token token, llama_pos pos) {
    const int32_t i = llama_batch_ext_add_token(batch, 0, token);
    llama_batch_ext_set_pos(batch, i, &pos);
}
}

int reassist_generate(const std::string &model_path, const std::string &prompt,
                      std::ostream &output, std::ostream &diagnostics,
                      int threads, int max_tokens, const std::function<bool()> &cancelled,
                      const std::function<void(int64_t)> &decode_duration) {
    auto fail = [&](const char *msg) {
        diagnostics << "ReAssist: " << msg << '\n';
        return 2;
    };
    try {
        if (threads<1 || threads>kMaxThreads || max_tokens<1 || max_tokens>kMaxGenerate)
            return fail("invalid workload budget");
        if (cancelled && cancelled()) return fail("cancelled before model load");
        const std::filesystem::path path(model_path);
        if (!path.is_absolute() || std::filesystem::is_symlink(path)
            || !std::filesystem::is_regular_file(path)
            || path.extension() != ".gguf"
            || std::filesystem::file_size(path) < 16
            || std::filesystem::file_size(path) > kMaxModel)
            return fail("invalid local model path or size");
        std::ifstream input(path, std::ios::binary);
        char magic[4] = {};
        if (!input.read(magic,4) || std::memcmp(magic,"GGUF",4) != 0)
            return fail("invalid GGUF header");
        input.close();
        if (prompt.empty() || prompt.size() > 4096 ||
            prompt.find('\0') != std::string::npos) return fail("invalid or oversized prompt");
        Backend backend;
        auto params = llama_model_default_params();
        params.n_gpu_layers = 0;
        params.check_tensors = true;
        std::unique_ptr<llama_model, decltype(&llama_model_free)> model(
            llama_model_load_from_file(path.c_str(), params), llama_model_free);
        if (!model || llama_model_has_encoder(model.get()) || !llama_model_has_decoder(model.get()))
            return fail("unsupported or failed model");
        const auto *vocab = llama_model_get_vocab(model.get());
        const int n = -llama_tokenize(vocab,prompt.data(),prompt.size(),nullptr,0,true,false);
        if (n <= 0 || n + max_tokens > kContext) return fail("prompt token budget exceeded");
        std::vector<llama_token> tokens(n);
        if (llama_tokenize(vocab,prompt.data(),prompt.size(),tokens.data(),n,true,false)!=n)
            return fail("tokenization failed");
        auto cp = llama_context_default_params();
        cp.n_ctx = kContext;
        cp.n_batch = kContext;
        cp.n_ubatch = 128;
        cp.n_threads = threads;
        cp.n_threads_batch = threads;
        cp.offload_kqv = false;
        cp.op_offload = false;
        std::unique_ptr<llama_context, decltype(&llama_free)> ctx(
            llama_init_from_model(model.get(),cp), llama_free);
        if (!ctx) return fail("context creation failed");
        std::unique_ptr<llama_sampler, decltype(&llama_sampler_free)> sampler(
            llama_sampler_init_greedy(), llama_sampler_free);
        std::unique_ptr<llama_batch_ext, decltype(&llama_batch_ext_free)> batch(
            llama_batch_ext_init(ctx.get()), llama_batch_ext_free);
        if (!sampler || !batch) return fail("allocation failed");
        llama_batch_ext_clear(batch.get());
        for (int i=0;i<n;++i) batch_token(batch.get(),tokens[i],i);
        llama_batch_ext_set_output_logits(batch.get(),n-1,true);
        int emitted=0;
        for (int i=0;i<max_tokens;++i) {
            if (cancelled && cancelled()) return fail("cancelled before decode");
            const auto start=std::chrono::steady_clock::now();
            if (llama_process(ctx.get(),LLAMA_PROCESS_TYPE_DECODE,batch.get()) != 0)
                return fail("decode failed");
            const auto elapsed=std::chrono::duration_cast<std::chrono::nanoseconds>(
                std::chrono::steady_clock::now()-start).count();
            if (cancelled && cancelled()) return fail("cancelled after decode");
            // First iteration includes prefill; do not report it as token decode.
            if (i>0 && decode_duration && elapsed>0) decode_duration(elapsed);
            if (cancelled && cancelled()) return fail("cancelled after reporting");
            const llama_token token=llama_sampler_sample(sampler.get(),ctx.get(),-1);
            if (llama_vocab_is_eog(vocab,token)) break;
            char piece[4096];
            const int len=llama_token_to_piece(vocab,token,piece,sizeof(piece),0,false);
            if (len<0 || len>static_cast<int>(sizeof(piece))) return fail("token decoding failed");
            output.write(piece,len);
            output.flush();
            ++emitted;
            llama_batch_ext_clear(batch.get());
            batch_token(batch.get(),token,n+i);
            llama_batch_ext_set_output_logits(batch.get(),0,true);
        }
        output << '\n';
        diagnostics << "ReAssist generated tokens: " << emitted << '\n';
        return emitted>0 ? 0 : fail("no generated tokens");
    } catch (const std::exception &e) {
        return fail(e.what());
    }
}
