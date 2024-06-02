from django.shortcuts import render

def home(request):
    context = {
        'key' : 'value'
    }
    return render(request, 'microcentral/home.html', context)