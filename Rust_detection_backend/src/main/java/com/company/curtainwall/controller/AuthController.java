package com.company.curtainwall.controller;

import com.company.curtainwall.common.ApiResponse;
import com.company.curtainwall.service.SysUserService;
import lombok.Data;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/auth")
@RequiredArgsConstructor
public class AuthController {

    private final SysUserService sysUserService;

    @PostMapping("/login")
    public ApiResponse<String> login(@RequestBody LoginRequest request) {
        String token = sysUserService.login(request.getUsername(), request.getPassword());
        return ApiResponse.success("Login successful", token);
    }

    @PostMapping("/register")
    public ApiResponse<Void> register(@RequestBody RegisterRequest request) {
        sysUserService.register(request.getUsername(), request.getPassword());
        return ApiResponse.success("Registration successful");
    }

    @Data
    public static class LoginRequest {
        private String username;
        private String password;
    }

    @Data
    public static class RegisterRequest {
        private String username;
        private String password;
        private String confirm;
    }
}
