import {ref} from 'vue'
import {api} from '../../core/http/api'

// Password inputs remain scoped to the SettingsView lifetime.
export function useAdminSettings(l){
const changing=ref(false),currentPassword=ref(''),newPassword=ref(''),confirmation=ref(''),passwordBusy=ref(false);async function updatePassword(){if(passwordBusy.value)return;if(newPassword.value!==confirmation.value){l.fail(new Error('两次输入的新密码不一致'));return}passwordBusy.value=true;try{await api('/password','POST',{current_password:currentPassword.value,new_password:newPassword.value});currentPassword.value='';newPassword.value='';confirmation.value='';changing.value=false;l.notify('管理员密码已修改，其他登录会话已失效')}catch(e){l.fail(e)}finally{passwordBusy.value=false}}
async function logout(){try{await api('/logout','POST',{});window.dispatchEvent(new Event('auth-expired'))}catch(e){l.fail(e)}}
return {changing,currentPassword,newPassword,confirmation,passwordBusy,updatePassword,logout}
}
