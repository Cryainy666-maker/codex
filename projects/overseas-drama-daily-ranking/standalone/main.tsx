import React from 'react';
import {createRoot} from 'react-dom/client';
import OwnedDashboard from '../app/OwnedDashboard';
import Dashboard from '../app/Dashboard';
import TopFiveDashboard from '../app/TopFiveDashboard';
import '../app/globals.css';
import '../app/owned.css';
createRoot(document.getElementById('root')!).render(location.pathname==='/'||location.pathname==='/publisher'?<TopFiveDashboard/>:location.pathname==='/archive'?<><div style={{padding:15,background:'#edf2f6',fontSize:12}}><a href="/">← 返回独立榜单</a>　历史参考档案；旧来源更新已停用。</div><Dashboard/></>:<OwnedDashboard/>);
