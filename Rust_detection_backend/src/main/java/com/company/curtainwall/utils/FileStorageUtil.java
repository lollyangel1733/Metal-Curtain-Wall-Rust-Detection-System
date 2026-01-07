package com.company.curtainwall.utils;

import org.springframework.stereotype.Component;
import org.springframework.web.multipart.MultipartFile;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.UUID;

@Component
public class FileStorageUtil {
    // 确保这个目录存在，或者项目启动时自动创建
    private final String UPLOAD_DIR = "uploads" + File.separator;

    public String saveFile(MultipartFile file) throws IOException {
        if (file == null || file.isEmpty())
            return null;

        File dir = new File(UPLOAD_DIR);
        if (!dir.exists())
            dir.mkdirs();

        // 防止文件名冲突
        String filename = UUID.randomUUID().toString().replace("-", "") + "_" + file.getOriginalFilename();
        Path path = Paths.get(UPLOAD_DIR + filename);
        Files.write(path, file.getBytes());

        // 返回相对路径或绝对路径，这里返回相对路径用于演示
        return UPLOAD_DIR + filename;
    }
}