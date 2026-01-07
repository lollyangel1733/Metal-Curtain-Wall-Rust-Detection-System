package com.company.curtainwall.config;

import org.springframework.context.annotation.Configuration;
import org.springframework.web.servlet.config.annotation.ResourceHandlerRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

@Configuration
public class WebConfig implements WebMvcConfigurer {

    @Override
    public void addResourceHandlers(ResourceHandlerRegistry registry) {
        // 获取当前工作目录 (项目根目录)
        String projectRoot = System.getProperty("user.dir");
        
        // 映射 /images/** 到本地文件系统
        // 注意：file: 后面需要接绝对路径，且以 / 结尾
        // Windows下 user.dir 可能是 D:\Projects... 需要确保 file: 协议正确处理
        registry.addResourceHandler("/images/**")
                .addResourceLocations("file:" + projectRoot + "/images/");
    }
}
