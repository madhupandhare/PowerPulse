from django.shortcuts import render, redirect
from django.contrib import messages
from django.views import View
from .services import CognitoService, DynamoDBUserService
from powerpulse_core.utils import generate_id


class SignUpView(View):
    def get(self, request):
        return render(request, 'power_user/signup.html')
    
    def post(self, request):
        username = request.POST.get('username')  # email input
        email = username
        password = request.POST.get('password')
        first_name = request.POST.get('first_name', '')
        last_name = request.POST.get('last_name', '')
        manual_user_id = request.POST.get('user_id', '').strip()

        cognito_service = CognitoService()
        result = cognito_service.sign_up(username, password, email)

        if result['success']:
            confirm_result = cognito_service.admin_confirm_sign_up(username)

            if confirm_result['success']:
                db_service = DynamoDBUserService()

                # ✅ Use user-provided ID if present, else auto-generate
                user_id = manual_user_id if manual_user_id else generate_id('user_')

                # ✅ Pass correct email and username
                db_result = db_service.create_user(
                    user_id=user_id,
                    email=email,
                    username=username,
                    cognito_sub=result['user_sub'],
                    first_name=first_name,
                    last_name=last_name
                )

                # ✅ Store clean session data
                request.session['username'] = username
                request.session['user_id'] = user_id
                request.session['email'] = email
                request.session['first_name'] = first_name
                request.session['last_name'] = last_name

                display_name = first_name if first_name else username
                messages.success(request, f'Welcome {display_name}! Your account has been created successfully.')
                return redirect('power_dashboard:index')
            else:
                messages.error(request, f'Account created but confirmation failed: {confirm_result["error"]}')
                return redirect('power_user:signin')
        else:
            messages.error(request, f'Registration failed: {result["error"]}')
            return render(request, 'power_user/signup.html')

class SignInView(View):
    def get(self, request):
        return render(request, 'power_user/signin.html')

    def post(self, request):
        username = request.POST.get('username')
        password = request.POST.get('password')

        cognito_service = CognitoService()
        result = cognito_service.sign_in(username, password)

        if result['success']:
            request.session['username'] = username
            db_service = DynamoDBUserService()
            try:
                user_result = db_service.get_user_by_email(username)
                if user_result.get('success') and user_result.get('user'):
                    user_obj = user_result['user']
                    # ✅ Fix key mismatch here
                    user_id = user_obj.get('UserID') or user_obj.get('user_id')
                    request.session['user_id'] = user_id
                    request.session['email'] = username
            except Exception as e:
                print(f"⚠️ DynamoDB lookup failed: {e}")

            messages.success(request, 'Signed in successfully.')
            return redirect('power_dashboard:index')
        else:
            messages.error(request, f'Sign in failed: {result["error"]}')
            return render(request, 'power_user/signin.html')


class ProfileView(View):
    def get(self, request):
        username = request.session.get('username')
        user_id = request.session.get('user_id')

        if not username:
            return redirect('power_user:signin')

        db_service = DynamoDBUserService()
        user_data = None

        try:
            if user_id:
                result = db_service.get_user_by_id(user_id)
            else:
                result = db_service.get_user_by_email(username)

            if result.get('success') and result.get('user'):
                user_data = result['user']
        except Exception as e:
            messages.warning(request, f'⚠️ Unable to load full profile: {e}')

        if not user_data:
            user_data = {
                'UserID': user_id or 'temp_user',
                'username': username,
                'email': username,
                'first_name': request.session.get('first_name', ''),
                'last_name': request.session.get('last_name', ''),
                'phone': '',
                'address': '',
                'city': '',
                'gender': '',
                'company': '',
                'is_active': True,
                'created_at': ''
            }

        return render(request, 'power_user/profile.html', {'user': user_data})

    def post(self, request):
        user_id = request.session.get('user_id')
        if not user_id:
            messages.error(request, 'Please log in to update your profile')
            return redirect('power_user:signin')

        db_service = DynamoDBUserService()

        if request.POST.get('action') == 'delete':
            result = db_service.delete_user(user_id)
            if result['success']:
                request.session.flush()
                messages.success(request, 'Your account has been deleted successfully.')
                return redirect('power_user:signin')
            else:
                messages.error(request, f'Failed to delete account: {result.get("error")}')
                return redirect('power_user:profile')

        # ✅ Update form fields
        update_fields = {
            'first_name': request.POST.get('first_name', ''),
            'last_name': request.POST.get('last_name', ''),
            'phone': request.POST.get('phone', ''),
            'address': request.POST.get('address', ''),
            'city': request.POST.get('city', ''),
            'gender': request.POST.get('gender', ''),
            'company': request.POST.get('company', '')
        }

        result = db_service.update_user(user_id, **update_fields)

        if result['success']:
            messages.success(request, 'Profile updated successfully!')
        else:
            messages.error(request, f'Failed to update profile: {result.get("error")}')
        
        return redirect('power_user:profile')


class ConfirmSignUpView(View):
    def get(self, request):
        return render(request, 'power_user/confirm_signup.html')

    def post(self, request):
        username = request.POST.get('username')
        confirmation_code = request.POST.get('confirmation_code')

        cognito_service = CognitoService()
        result = cognito_service.confirm_sign_up(username, confirmation_code)

        if result['success']:
            messages.success(request, 'Account confirmed successfully. You can now sign in.')
            return redirect('power_user:signin')
        else:
            messages.error(request, f'Confirmation failed: {result["error"]}')
            return render(request, 'power_user/confirm_signup.html')


class LogoutView(View):
    def get(self, request):
        request.session.flush()
        messages.success(request, 'You have been logged out successfully.')
        return redirect('power_user:signin')
