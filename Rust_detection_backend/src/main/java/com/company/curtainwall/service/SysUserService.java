package com.company.curtainwall.service;

import com.baomidou.mybatisplus.extension.service.IService;
import com.company.curtainwall.entity.SysUser;

public interface SysUserService extends IService<SysUser> {
    String login(String username, String password);
    void register(String username, String password);
}
