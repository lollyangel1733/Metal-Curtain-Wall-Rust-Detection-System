package com.company.curtainwall.service.impl;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
import com.company.curtainwall.entity.SysUser;
import com.company.curtainwall.mapper.SysUserMapper;
import com.company.curtainwall.service.SysUserService;
import com.company.curtainwall.utils.JwtUtil;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

@Service
@RequiredArgsConstructor
public class SysUserServiceImpl extends ServiceImpl<SysUserMapper, SysUser> implements SysUserService {

    private final JwtUtil jwtUtil;

    @Override
    public String login(String username, String password) {
        // TODO: Implement password hashing and validation
        SysUser user = this.getOne(new LambdaQueryWrapper<SysUser>().eq(SysUser::getUsername, username));
        if (user == null || !user.getPasswordHash().equals(password)) { // Plain text for now, should be hashed
            throw new RuntimeException("Invalid username or password");
        }
        return jwtUtil.generateToken(username);
    }

    @Override
    public void register(String username, String password) {
        // TODO: Implement password hashing
        SysUser user = new SysUser();
        user.setUsername(username);
        user.setPasswordHash(password); // Plain text for now
        user.setRole("user");
        user.setStatus(1);
        this.save(user);
    }
}
