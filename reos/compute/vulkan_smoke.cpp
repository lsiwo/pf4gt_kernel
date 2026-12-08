// SPDX-License-Identifier: Apache-2.0
// Bounded Vulkan affine/ReLU and matrix multiplication smoke tests.
#include "tensor_fixture.h"
#include <string>
#include <vulkan/vulkan.h>
#include <algorithm>
#include <array>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>

constexpr uint32_t N=1024;
static_assert(N==re_compute::N,"fixture dimensions must match");
static void check(VkResult r,const char* where) {
    if(r!=VK_SUCCESS) throw std::runtime_error(std::string(where)+": "+std::to_string(r));
}
template<class T> T init(VkStructureType type) { T v{}; v.sType=type; return v; }
struct Resources {
    VkInstance instance{};
    VkDevice device{};
    VkBuffer buffer{};
    VkDeviceMemory memory{};
    VkDescriptorSetLayout layout{};
    VkDescriptorPool pool{};
    VkPipelineLayout pipeline_layout{};
    VkShaderModule shader{};
    VkPipeline pipeline{};
    VkCommandPool commands{};
    VkFence fence{};
    void* mapped{};
    bool submitted=false;
    ~Resources() {
        if(device) {
            if(submitted) vkDeviceWaitIdle(device);
            if(mapped) vkUnmapMemory(device,memory);
            if(fence) vkDestroyFence(device,fence,nullptr);
            if(commands) vkDestroyCommandPool(device,commands,nullptr);
            if(pipeline) vkDestroyPipeline(device,pipeline,nullptr);
            if(shader) vkDestroyShaderModule(device,shader,nullptr);
            if(pipeline_layout) vkDestroyPipelineLayout(device,pipeline_layout,nullptr);
            if(pool) vkDestroyDescriptorPool(device,pool,nullptr);
            if(layout) vkDestroyDescriptorSetLayout(device,layout,nullptr);
            if(buffer) vkDestroyBuffer(device,buffer,nullptr);
            if(memory) vkFreeMemory(device,memory,nullptr);
            vkDestroyDevice(device,nullptr);
        }
        if(instance) vkDestroyInstance(instance,nullptr);
    }
};
static std::vector<uint32_t> read_shader(const char* path) {
    std::ifstream in(path,std::ios::binary|std::ios::ate);
    const auto size=in.tellg();
    if(!in || size<20 || size>65536 || size%4!=0) throw std::runtime_error("invalid SPIR-V size");
    std::vector<uint32_t> code(static_cast<size_t>(size)/4);
    in.seekg(0);
    if(!in.read(reinterpret_cast<char*>(code.data()),size) || code.front()!=0x07230203u)
        throw std::runtime_error("invalid SPIR-V");
    return code;
}
static int32_t input(uint32_t i) { return static_cast<int32_t>(i%257)-128; }

int main(int argc,char** argv) {
    if(argc==2 && std::string(argv[1])=="--cpu-matmul") {
        const auto result=re_compute::reference(re_compute::fixture());
        int64_t checksum=0;
        for(uint32_t i=2*N;i<3*N;++i) checksum+=result[i];
        std::cout<<"backend=cpu_reference\noperation=matmul_relu\nchecksum="<<checksum<<"\nrelease_ready=false\n";
        return 0;
    }
    if(argc!=2 && !(argc==3 && std::string(argv[1])=="--matmul")) {
        std::cerr<<"usage: recompute-vulkan [--matmul] trusted-built-shader.spv | --cpu-matmul\n"; return 2;
    }
    const bool matrix=argc==3;
    const VkDeviceSize BYTES=(matrix?re_compute::WORDS:N)*sizeof(int32_t);
    try {
        auto code=read_shader(argv[argc-1]);
        Resources r;
        auto app=init<VkApplicationInfo>(VK_STRUCTURE_TYPE_APPLICATION_INFO);
        app.pApplicationName="ReCompute smoke";
        app.apiVersion=VK_API_VERSION_1_0;
        auto ici=init<VkInstanceCreateInfo>(VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO);
        ici.pApplicationInfo=&app;
        check(vkCreateInstance(&ici,nullptr,&r.instance),"instance");
        uint32_t count=0;
        check(vkEnumeratePhysicalDevices(r.instance,&count,nullptr),"enumerate count");
        if(!count || count>32) throw std::runtime_error("unsupported device count");
        std::vector<VkPhysicalDevice> devices(count);
        check(vkEnumeratePhysicalDevices(r.instance,&count,devices.data()),"enumerate devices");
        VkPhysicalDevice physical{};
        VkPhysicalDeviceProperties props{};
        uint32_t family=0;
        // Prefer a GPU over software/CPU Vulkan; report actual selected device type.
        for(int pass=0;pass<2 && !physical;++pass) for(auto p:devices) {
            VkPhysicalDeviceProperties candidate{};
            vkGetPhysicalDeviceProperties(p,&candidate);
            bool gpu=candidate.deviceType==VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU ||
                     candidate.deviceType==VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU ||
                     candidate.deviceType==VK_PHYSICAL_DEVICE_TYPE_VIRTUAL_GPU;
            if((pass==0)!=gpu) continue;
            uint32_t n=0;
            vkGetPhysicalDeviceQueueFamilyProperties(p,&n,nullptr);
            if(!n || n>256) continue;
            std::vector<VkQueueFamilyProperties> q(n);
            vkGetPhysicalDeviceQueueFamilyProperties(p,&n,q.data());
            for(uint32_t i=0;i<n;++i) if(q[i].queueCount && (q[i].queueFlags&VK_QUEUE_COMPUTE_BIT)) {
                physical=p; family=i; props=candidate; break;
            }
            if(physical) break;
        }
        if(!physical) throw std::runtime_error("no compute queue");
        std::cout<<"device="<<props.deviceName<<"\nvendor_id="<<props.vendorID
                 <<"\ndevice_type="<<props.deviceType<<"\napi_version="<<props.apiVersion<<"\n";
        float priority=1.0f;
        auto qi=init<VkDeviceQueueCreateInfo>(VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO);
        qi.queueFamilyIndex=family; qi.queueCount=1; qi.pQueuePriorities=&priority;
        auto di=init<VkDeviceCreateInfo>(VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO);
        di.queueCreateInfoCount=1; di.pQueueCreateInfos=&qi;
        check(vkCreateDevice(physical,&di,nullptr,&r.device),"device");
        VkQueue queue{};
        vkGetDeviceQueue(r.device,family,0,&queue);
        auto bi=init<VkBufferCreateInfo>(VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO);
        bi.size=BYTES; bi.usage=VK_BUFFER_USAGE_STORAGE_BUFFER_BIT; bi.sharingMode=VK_SHARING_MODE_EXCLUSIVE;
        check(vkCreateBuffer(r.device,&bi,nullptr,&r.buffer),"buffer");
        VkMemoryRequirements req{};
        vkGetBufferMemoryRequirements(r.device,r.buffer,&req);
        VkPhysicalDeviceMemoryProperties mem{};
        vkGetPhysicalDeviceMemoryProperties(physical,&mem);
        uint32_t index=mem.memoryTypeCount;
        const auto flags=VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
        for(uint32_t i=0;i<mem.memoryTypeCount;++i)
            if((req.memoryTypeBits&(1u<<i)) && (mem.memoryTypes[i].propertyFlags&flags)==flags) { index=i; break; }
        if(index==mem.memoryTypeCount || req.size>1024*1024) throw std::runtime_error("no bounded coherent memory");
        auto ai=init<VkMemoryAllocateInfo>(VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO);
        ai.allocationSize=req.size; ai.memoryTypeIndex=index;
        check(vkAllocateMemory(r.device,&ai,nullptr,&r.memory),"allocate");
        check(vkBindBufferMemory(r.device,r.buffer,r.memory,0),"bind");
        check(vkMapMemory(r.device,r.memory,0,BYTES,0,&r.mapped),"map");
        auto* values=static_cast<int32_t*>(r.mapped);
        const auto initial=re_compute::fixture();
        if(matrix) std::copy(initial.begin(),initial.end(),values);
        else for(uint32_t i=0;i<N;++i) values[i]=input(i);
        VkDescriptorSetLayoutBinding binding{};
        binding.descriptorType=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER; binding.descriptorCount=1;
        binding.stageFlags=VK_SHADER_STAGE_COMPUTE_BIT;
        auto li=init<VkDescriptorSetLayoutCreateInfo>(VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO);
        li.bindingCount=1; li.pBindings=&binding;
        check(vkCreateDescriptorSetLayout(r.device,&li,nullptr,&r.layout),"descriptor layout");
        VkDescriptorPoolSize ps{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,1};
        auto pi=init<VkDescriptorPoolCreateInfo>(VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO);
        pi.maxSets=1; pi.poolSizeCount=1; pi.pPoolSizes=&ps;
        check(vkCreateDescriptorPool(r.device,&pi,nullptr,&r.pool),"descriptor pool");
        auto si=init<VkDescriptorSetAllocateInfo>(VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO);
        si.descriptorPool=r.pool; si.descriptorSetCount=1; si.pSetLayouts=&r.layout;
        VkDescriptorSet set{};
        check(vkAllocateDescriptorSets(r.device,&si,&set),"descriptor set");
        VkDescriptorBufferInfo db{r.buffer,0,BYTES};
        auto write=init<VkWriteDescriptorSet>(VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET);
        write.dstSet=set; write.descriptorCount=1; write.descriptorType=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER; write.pBufferInfo=&db;
        vkUpdateDescriptorSets(r.device,1,&write,0,nullptr);
        auto pli=init<VkPipelineLayoutCreateInfo>(VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO);
        pli.setLayoutCount=1; pli.pSetLayouts=&r.layout;
        check(vkCreatePipelineLayout(r.device,&pli,nullptr,&r.pipeline_layout),"pipeline layout");
        auto sm=init<VkShaderModuleCreateInfo>(VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO);
        sm.codeSize=code.size()*sizeof(uint32_t); sm.pCode=code.data();
        check(vkCreateShaderModule(r.device,&sm,nullptr,&r.shader),"shader");
        auto cp=init<VkComputePipelineCreateInfo>(VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO);
        cp.layout=r.pipeline_layout;
        cp.stage=init<VkPipelineShaderStageCreateInfo>(VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO);
        cp.stage.stage=VK_SHADER_STAGE_COMPUTE_BIT; cp.stage.module=r.shader; cp.stage.pName="main";
        check(vkCreateComputePipelines(r.device,VK_NULL_HANDLE,1,&cp,nullptr,&r.pipeline),"pipeline");
        auto ci=init<VkCommandPoolCreateInfo>(VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO);
        ci.queueFamilyIndex=family;
        check(vkCreateCommandPool(r.device,&ci,nullptr,&r.commands),"command pool");
        auto ca=init<VkCommandBufferAllocateInfo>(VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO);
        ca.commandPool=r.commands; ca.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY; ca.commandBufferCount=1;
        VkCommandBuffer cmd{};
        check(vkAllocateCommandBuffers(r.device,&ca,&cmd),"command buffer");
        auto begin=init<VkCommandBufferBeginInfo>(VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO);
        begin.flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
        check(vkBeginCommandBuffer(cmd,&begin),"begin");
        vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_COMPUTE,r.pipeline);
        vkCmdBindDescriptorSets(cmd,VK_PIPELINE_BIND_POINT_COMPUTE,r.pipeline_layout,0,1,&set,0,nullptr);
        if(matrix) vkCmdDispatch(cmd,4,4,1);
        else vkCmdDispatch(cmd,N/64,1,1);
        auto barrier=init<VkMemoryBarrier>(VK_STRUCTURE_TYPE_MEMORY_BARRIER);
        barrier.srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT; barrier.dstAccessMask=VK_ACCESS_HOST_READ_BIT;
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&barrier,0,nullptr,0,nullptr);
        check(vkEndCommandBuffer(cmd),"end");
        auto fi=init<VkFenceCreateInfo>(VK_STRUCTURE_TYPE_FENCE_CREATE_INFO);
        check(vkCreateFence(r.device,&fi,nullptr,&r.fence),"fence");
        auto submit=init<VkSubmitInfo>(VK_STRUCTURE_TYPE_SUBMIT_INFO);
        submit.commandBufferCount=1; submit.pCommandBuffers=&cmd;
        check(vkQueueSubmit(queue,1,&submit,r.fence),"submit");
        r.submitted=true;
        check(vkWaitForFences(r.device,1,&r.fence,VK_TRUE,5000000000ULL),"wait");
        r.submitted=false;
        if(matrix) {
            const auto expected=re_compute::reference(initial);
            for(uint32_t i=0;i<re_compute::WORDS;++i) if(values[i]!=expected[i])
                throw std::runtime_error("matrix reference/input mismatch at "+std::to_string(i));
            int64_t checksum=0;
            for(uint32_t i=2*N;i<3*N;++i) checksum+=values[i];
            std::cout<<"operation=matmul_relu\ninput_preserved=2048/2048\nchecksum="<<checksum<<"\n";
        } else {
            for(uint32_t i=0;i<N;++i) if(values[i]!=std::max(0,input(i)*3+7))
                throw std::runtime_error("CPU reference mismatch at "+std::to_string(i));
            std::cout<<"operation=affine_relu\n";
        }
        std::cout<<"reference_match="<<N<<"/"<<N<<"\nrelease_ready=false\n";
        return 0;
    } catch(const std::exception& e) { std::cerr<<e.what()<<"\n"; return 2; }
}
