from django.contrib.auth import get_user_model
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.generics import CreateAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from surveys.permissions import IsAdminRole
from .serializers import AdminUserSerializer, ChangePasswordSerializer, RegisterSerializer, UserSerializer

User = get_user_model()

_401 = OpenApiResponse(description='Unauthorized.')
_403 = OpenApiResponse(description='Admin role required.')
_400 = OpenApiResponse(description='Validation error.')


@extend_schema(tags=['auth'], summary='Register a new user', responses={201: UserSerializer, 400: _400}, auth=[])
class RegisterView(CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


@extend_schema(tags=['auth'])
class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary='Get current user profile', responses={200: UserSerializer, 401: _401})
    def get(self, request):
        return Response(UserSerializer(request.user).data)

    @extend_schema(summary='Update current user profile', request=UserSerializer, responses={200: UserSerializer, 400: _400, 401: _401})
    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


@extend_schema(tags=['auth'])
class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary='Change password',
        request=ChangePasswordSerializer,
        responses={200: OpenApiResponse(description='Password updated.'), 400: _400, 401: _401},
    )
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data['new_password'])
        request.user.save()
        return Response({'detail': 'Password updated successfully.'})


@extend_schema_view(
    list=extend_schema(tags=['users'], summary='List users', responses={200: AdminUserSerializer(many=True), 401: _401, 403: _403}),
    retrieve=extend_schema(tags=['users'], summary='Retrieve a user', responses={200: AdminUserSerializer, 401: _401, 403: _403}),
    create=extend_schema(tags=['users'], summary='Create a user', responses={201: AdminUserSerializer, 400: _400, 401: _401, 403: _403}),
    update=extend_schema(tags=['users'], summary='Replace a user', responses={200: AdminUserSerializer, 400: _400, 401: _401, 403: _403}),
    partial_update=extend_schema(tags=['users'], summary='Partially update a user', responses={200: AdminUserSerializer, 400: _400, 401: _401, 403: _403}),
    destroy=extend_schema(tags=['users'], summary='Delete a user', responses={204: None, 401: _401, 403: _403}),
)
class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all().order_by('-date_joined')
    serializer_class = AdminUserSerializer

    def get_permissions(self):
        return [IsAuthenticated(), IsAdminRole()]
